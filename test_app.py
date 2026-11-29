import unittest
import io
from pathlib import Path
from unittest.mock import patch

from app import (
    SYSTEM_PROMPT,
    PET_NAME_REQUEST_RE,
    JEALOUS_TRIGGER_RE,
    APOLOGY_RE,
    app,
    build_chat_messages,
    history,
    is_repetitive_reply,
    parse_reply,
    available_models,
)


class ParseReplyTests(unittest.TestCase):
    def test_model_picker_lists_vrm_files(self):
        response = app.test_client().get("/models")
        self.assertEqual(response.status_code, 200)
        filenames = {model["filename"] for model in response.json["models"]}
        self.assertIn("character.vrm", filenames)
        self.assertTrue(all(model["filename"].lower().endswith(".vrm")
                            for model in response.json["models"]))
        self.assertEqual(
            filenames,
            {model["filename"] for model in available_models()},
        )

    def test_model_upload_rejects_non_vrm_file(self):
        response = app.test_client().post(
            "/models/upload",
            data={"model": (io.BytesIO(b"not a vrm"), "wrong.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Only .vrm", response.json["error"])

    def test_character_library_uses_mila_display_name(self):
        response = app.test_client().get("/characters")
        self.assertEqual(response.status_code, 200)
        mila = next(
            (item for item in response.json["characters"]
             if item["filename"] == "character.vrm"),
            None,
        )
        self.assertIsNotNone(mila)
        self.assertEqual(mila["id"], "mila")
        self.assertEqual(mila["displayName"], "Mila")
        self.assertEqual(mila["format"], "VRM")

    def test_character_activation_and_rename_routes(self):
        metadata_path = Path("static/models/characters.json")
        original = metadata_path.read_text(encoding="utf-8")
        self.addCleanup(
            lambda: metadata_path.write_text(original, encoding="utf-8")
        )
        data = app.test_client().get("/characters").json
        first = data["characters"][0]

        activation = app.test_client().post(
            f"/characters/{first['id']}/activate"
        )
        self.assertEqual(activation.status_code, 200)
        self.assertEqual(activation.json["activeCharacterId"], first["id"])

        rename = app.test_client().post(
            f"/characters/{first['id']}/rename",
            json={"displayName": "Test Character"},
        )
        self.assertEqual(rename.status_code, 200)
        self.assertEqual(rename.json["character"]["displayName"], "Test Character")


    def test_character_library_modal_and_animation_reset_are_present(self):
        html = Path("templates/index.html").read_text(encoding="utf-8")
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        css = Path("static/css/style.css").read_text(encoding="utf-8")
        self.assertIn("character-library-modal", html)
        self.assertIn("Character Library", html)
        self.assertIn("stopAvatarAnimations", script)
        self.assertIn("VRMUtils.deepDispose", script)
        self.assertIn("activeAnim = null", script)
        self.assertIn("character-card", css)

    def test_legacy_vrm_orientation_and_closeup_framing_are_preserved(self):
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        css = Path("static/css/style.css").read_text(encoding="utf-8")
        self.assertIn("camera.position.set(0, 1.35, 0.7)", script)
        self.assertIn("camera.lookAt(0, 1.3, 0)", script)
        self.assertIn("vrm.scene.rotation.y +=", script)
        self.assertIn("useNativeArmPose = isLegacyVrm", script)
        self.assertIn("gltf.parser.json.extensions?.VRM", script)
        self.assertIn("new ResizeObserver(resizeAvatar)", script)
        avatar_styles = css.split("#avatar {", 1)[1].split("}", 1)[0]
        self.assertIn("top: 40%;", avatar_styles)
        self.assertNotIn("setTimeout(waveHello", script)

    def test_idle_animation_and_response_gaze_are_present(self):
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        self.assertIn("function applyIdleMotion(t, dt)", script)
        self.assertIn("function updateIdleGaze(t, dt)", script)
        self.assertIn("function updateIdleExpression(t)", script)
        self.assertIn("function playConversationReaction(emotion)", script)
        self.assertIn("runAnimation(dt)", script)
        self.assertIn("vrm.update(dt)", script)

    def test_camera_uses_shared_closeup_framing_for_every_vrm(self):
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        normalized_script = " ".join(script.split())
        self.assertIn("function positionModelCamera()", script)
        self.assertIn("camera.zoom = 1.3", script)
        self.assertIn(
            "const targetY = bounds.min.y + size.y * 0.89",
            script,
        )
        self.assertIn("const framingHeight = size.y * 0.32", script)
        self.assertIn("if (!vrm) return", script)
        self.assertIn("box.style.right = \"0\"", script)
        self.assertIn("box.style.top = \"0\"", script)
        self.assertIn("window.addEventListener(\"resize\", resizeAvatar)", script)
        self.assertIn("positionModelCamera()", script)
        self.assertIn("const targetX = center.x", script)
        self.assertIn('name === "leftUpperArm" ? 1.2 : -1.2', normalized_script)

    def test_selected_reply_language_is_included_in_system_prompt(self):
        self.assertIn("Respond only in Russian.", build_chat_messages("ru")[0]["content"])
        self.assertIn("Respond only in English.", build_chat_messages("en")[0]["content"])

    def test_bare_hi_uses_requested_greeting(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch("app.ollama.chat") as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "hi", "language": "en"},
            )

        chat.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json["reply"],
            "Hi there, how's your day going? I missed you baby",
        )

    def test_unsupported_reply_language_is_rejected(self):
        response = app.test_client().post(
            "/chat",
            json={"message": "Hello", "language": "fr"},
        )
        self.assertEqual(response.status_code, 400)

    def test_chat_uses_selected_language_even_when_message_is_in_another_language(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch(
            "app.ollama.chat",
            return_value={"message": {"content": "Привет!"}},
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "Hello", "language": "ru"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["language"], "ru")
        self.assertIn("Respond only in Russian.", chat.call_args.kwargs["messages"][0]["content"])

    def test_conversation_regression_matrix(self):
        cases = (
            ("hi", "Hello"),
            ("why did you assume I missed you?", "assumption"),
            ("you look cute today", "compliment"),
            ("I like making you happy", "affection"),
            ("instead, help me plan lunch", "subject change"),
            ("I am stressed about work", "serious"),
        )
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        for message, expected_theme in cases:
            history.append({"role": "user", "content": message})
            messages = build_chat_messages()
            self.assertEqual(messages[0]["role"], "system")
            self.assertEqual(messages[-1], {"role": "user", "content": message})
            history.append({
                "role": "assistant",
                "content": "Test response for " + expected_theme,
            })

        roles = [item["role"] for item in history]
        self.assertEqual(
            roles,
            ["user", "assistant", "user", "assistant", "user", "assistant",
             "user", "assistant", "user", "assistant", "user", "assistant"],
        )

    def test_false_assumption_prompt_rule_exists(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("do not assume a feeling", normalized_prompt)
        self.assertIn("base affectionate statements only", normalized_prompt)

    def test_reported_duplicate_is_rejected(self):
        duplicate = (
            "You're making me blush a little. I've been waiting for you all day "
            "to say that, and I'm so happy you got it!"
        )
        self.assertTrue(is_repetitive_reply(duplicate))
        with patch(
            "app.recent_assistant_replies",
            return_value=[duplicate],
        ):
            self.assertTrue(is_repetitive_reply(duplicate))

    def test_history_is_preserved_as_ordered_user_assistant_pairs(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        history.extend([
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "Hello!"},
            {"role": "user", "content": "why missed me?"},
            {"role": "assistant", "content": "You were on my mind."},
        ])
        roles = [message["role"] for message in history]
        self.assertEqual(
            roles,
            ["user", "assistant", "user", "assistant"],
        )

    def test_latest_turn_relevance_rule_is_present(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("answer the latest user message directly", normalized_prompt)
        self.assertIn("do not repeat an earlier assistant", normalized_prompt)

    def test_action_text_and_repeated_missed_phrase_are_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I missed you, baby! giggles What made you miss me so much?"
        ))
        with patch(
            "app.recent_assistant_replies",
            return_value=["I missed you, baby! What made you miss me?"],
        ):
            self.assertTrue(is_repetitive_reply(
                "I missed you, baby! How's your day?"
            ))

    def test_established_relationship_acceptance_rules_present(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("be mine", normalized_prompt)
        self.assertIn("established relationship", normalized_prompt)
        self.assertIn("do not say you are strangers", normalized_prompt)

    def test_bad_relationship_reset_templates_are_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I love you too, my sweet. Now let's get to know each other better, okay?"
        ))

    def test_missed_you_answer_should_not_explain_history(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("if he says he missed you", normalized_prompt)
        self.assertIn("i missed you, baby", normalized_prompt)
        self.assertNotIn("i missed you too", normalized_prompt)
        self.assertIn("do not explain the ten-year friendship", normalized_prompt)

    def test_bad_mommy_and_missed_you_templates_are_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "We're girlfriend and best friends, remember? Let's chat about something fun."
        ))
        self.assertTrue(is_repetitive_reply(
            "Even though we've been best friends for ten years, I get butterflies."
        ))

    def test_mommy_role_boundary_is_present(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("asks you to be his mommy", normalized_prompt)
        self.assertIn("stay his affectionate", normalized_prompt)
        self.assertIn("i can't be your mommy", normalized_prompt)

    def test_known_generic_template_is_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I love how you say that! Let's grab some coffee and chat properly "
            "- you know I'm always here for you, my dear."
        ))

    def test_pet_name_comfort_request_is_detected(self):
        self.assertTrue(PET_NAME_REQUEST_RE.search(
            "you don't have to call me sweetheart all the time"
        ))
        self.assertTrue(PET_NAME_REQUEST_RE.search("please stop calling me baby"))

    def test_exact_recent_reply_is_rejected(self):
        with patch(
            "app.recent_assistant_replies",
            return_value=["I love how you say that!"],
        ):
            self.assertTrue(is_repetitive_reply(
                "I love how you say that!"
            ))

    def test_pet_name_is_rejected_when_requested(self):
        self.assertTrue(is_repetitive_reply(
            "I understand, sweetheart.",
            avoid_pet_names=True,
        ))

    def test_affectionate_personality_preserves_catgirl_identity(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("cheerful, playful anime-style catgirl", prompt)
        self.assertIn("best friend of ten years", prompt)
        self.assertIn("romantic girlfriend", prompt)
        self.assertIn("catgirl friend", prompt)

    def test_cute_jealousy_behavior_is_in_prompt(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("cute jealousy", normalized_prompt)
        self.assertIn("why are you talking to other girls", normalized_prompt)
        self.assertIn("don't talk to me again", normalized_prompt)
        self.assertIn("if he immediately apologizes", normalized_prompt)
        self.assertIn("you have me", normalized_prompt)

    def test_jealousy_and_apology_patterns_are_detected(self):
        self.assertTrue(JEALOUS_TRIGGER_RE.search(
            "I met a girl and she has a boyfriend"
        ))
        self.assertTrue(JEALOUS_TRIGGER_RE.search(
            "I was talking to another girl"
        ))
        self.assertTrue(APOLOGY_RE.search("Sorry, I won't do it again"))

    def test_chat_returns_jealous_and_forgiving_actions(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        replies = iter((
            {"message": {"content": "[angry] Why are you talking to other girls? Don't talk to me again."}},
            {"message": {"content": "[happy] Mhm, don't worry. You have me, baby."}},
        ))
        with patch("app.ollama.chat", side_effect=lambda **kwargs: next(replies)):
            jealous = app.test_client().post(
                "/chat",
                json={"message": "I met a girl and she has a boyfriend", "language": "en"},
            )
            forgiveness = app.test_client().post(
                "/chat",
                json={"message": "Sorry, I won't do it again", "language": "en"},
            )

        self.assertEqual(jealous.status_code, 200)
        self.assertEqual(jealous.json["action"], "jealous_pout")
        self.assertEqual(jealous.json["emotion"], "angry")
        self.assertEqual(forgiveness.status_code, 200)
        self.assertEqual(forgiveness.json["action"], "forgive")

    def test_affectionate_language_and_frequency_rules_are_present(self):
        prompt = SYSTEM_PROMPT.lower()
        for pet_name in ("baby", "sweetheart", "honey", "darling", "love", "my dear"):
            self.assertIn(pet_name, prompt)
        self.assertIn("avoid repetitive pet names", prompt)
        self.assertIn("consecutive messages", prompt)

    def test_casual_questions_do_not_force_reassurance(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("match the emotional intensity to the conversation", prompt)
        self.assertIn("casual greetings", prompt)
        self.assertIn("do not say \"i'm always here for you\"", prompt)

    def test_shy_compliment_reactions_are_plain_text(self):
        prompt = SYSTEM_PROMPT.lower()
        normalized_prompt = " ".join(prompt.split())
        self.assertIn("sincere compliment", normalized_prompt)
        self.assertIn("playful romantic line", normalized_prompt)
        self.assertIn("made me blush", normalized_prompt)
        self.assertIn("do not use asterisks", normalized_prompt)

    def test_serious_conversations_without_unnecessary_flirting(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("drop the teasing completely", prompt)
        self.assertIn("listen first", prompt)
        self.assertIn("do not turn the nurturing tone", prompt)

    def test_existing_expression_tags_remain_supported(self):
        prompt = SYSTEM_PROMPT
        for tag in ("[neutral]", "[happy]", "[sad]", "[angry]", "[surprised]", "[relaxed]"):
            self.assertIn(tag, prompt)
        normalized_prompt = " ".join(prompt.lower().split())
        self.assertIn("at most one tag per reply", normalized_prompt)
        self.assertIn("never use a tag in two replies in a row", normalized_prompt)

    def test_no_thinking_rule_and_spoken_response_rules_are_preserved(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("do not use thinking", prompt)
        self.assertIn("return only the final spoken answer", prompt)
        self.assertIn("plain text only", prompt)
        self.assertIn("one to three sentences", prompt)

    def test_fast_pointer_fatigue_reaction_is_present(self):
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        self.assertIn("pointerSamples", script)
        self.assertIn("Honey, if you keep doing this, my eyes will be tired.", script)
        self.assertIn("Can you please stop that?", script)
        self.assertIn("Okay, you won. Happy now?", script)
        self.assertIn("playPointerFatigue", script)
        self.assertIn('showEmotion("angry")', script)
        self.assertIn('showEmotion("neutral")', script)
        self.assertIn("isNearAvatarFace", script)
        self.assertIn("POINTER_FATIGUE_WINDOW_MS", script)
        self.assertIn("POINTER_FATIGUE_MIN_DURATION_MS", script)
        self.assertIn("pointerFatigueWarningCount", script)
        self.assertIn("pointerFatigueWarningCount >= 3", script)

    def test_removes_paired_think_block(self):
        text, emotion = parse_reply("<think>I should say hi.</think> Hi!")
        self.assertEqual(text, "Hi!")
        self.assertEqual(emotion, "neutral")

    def test_removes_unmatched_closing_think_prefix(self):
        text, emotion = parse_reply(
            'Okay, I will answer briefly.\n\n</think>\n\n[happy] Hi!'
        )
        self.assertEqual(text, "Hi!")
        self.assertEqual(emotion, "happy")

    def test_drops_unclosed_think_block(self):
        text, emotion = parse_reply("<think>I am still reasoning")
        self.assertEqual(text, "")
        self.assertEqual(emotion, "neutral")

    def test_drops_unmarked_reasoning_monologue(self):
        text, emotion = parse_reply(
            'Okay, the user said "hi". Let me think of a natural reply.'
        )
        self.assertEqual(text, "")
        self.assertEqual(emotion, "neutral")

    def test_removes_think_marker_and_keeps_tagged_reply(self):
        text, emotion = parse_reply(
            "<think>\nI should choose a cheerful greeting.\n</think>\n[happy] Hi!"
        )
        self.assertEqual(text, "Hi!")
        self.assertEqual(emotion, "happy")

    def test_drops_planning_monologue(self):
        text, emotion = parse_reply(
            "We are in the middle of a conversation. I should respond warmly."
        )
        self.assertEqual(text, "")
        self.assertEqual(emotion, "neutral")

    def test_drops_continuing_conversation_monologue(self):
        text, emotion = parse_reply(
            'We are continuing a conversation where the user said "hi".'
        )
        self.assertEqual(text, "")
        self.assertEqual(emotion, "neutral")


if __name__ == "__main__":
    unittest.main()
