import unittest
import io
import re
from pathlib import Path
from unittest.mock import patch

from app import (
    SYSTEM_PROMPT,
    CASUAL_PERSONALITY_PROMPT,
    YANDERE_PERSONALITY_PROMPT,
    PET_NAME_REQUEST_RE,
    JEALOUS_TRIGGER_RE,
    APOLOGY_RE,
    app,
    build_chat_messages,
    get_reply_content,
    history,
    is_repetitive_reply,
    contextual_fallback,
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
        self.assertIn('id="settings-modal"', html)
        self.assertIn('id="open-settings"', html)
        self.assertIn("Character Library", html)
        self.assertIn('id="character-library-grid"', html)
        self.assertIn('id="add-character-button"', html)
        self.assertIn("stopAvatarAnimations", script)
        self.assertIn("VRMUtils.deepDispose", script)
        self.assertIn("activeAnim = null", script)
        self.assertIn("character-card", css)

    def test_settings_menu_contains_language_personality_and_character_sections(self):
        html = Path("templates/index.html").read_text(encoding="utf-8")
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        settings_markup = html.split('id="settings-modal"', 1)[1].split(
            'id="character-import-modal"', 1
        )[0]
        self.assertIn('id="language-select"', settings_markup)
        self.assertIn('id="personality-mode"', settings_markup)
        self.assertIn('id="character-library-grid"', settings_markup)
        self.assertNotIn('id="language-select"', html.split('id="prompt-form"', 1)[1])
        self.assertIn("settingsTrigger.addEventListener(\"click\", openSettingsPanel)", script)
        self.assertIn('event.key !== "Escape"', script)
        self.assertIn("loadCharacterLibrary(false)", script)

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

    def test_personality_modes_differ_for_the_same_conversation(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        history.extend([
            {"role": "user", "content": "I met another girl today."},
            {"role": "assistant", "content": "Oh, how did you meet her?"},
        ])

        casual = build_chat_messages("en", "casual")
        yandere = build_chat_messages("en", "yandere")

        self.assertEqual(casual[1:], yandere[1:])
        self.assertIn("mild and affectionate", casual[0]["content"])
        self.assertIn("more confident", yandere[0]["content"])
        normalized_yandere = " ".join(yandere[0]["content"].lower().split())
        self.assertIn("never threaten, guilt, manipulate", normalized_yandere)
        self.assertNotEqual(casual[0]["content"], yandere[0]["content"])

    def test_short_replies_are_interpreted_with_prior_context_in_both_modes(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        scenarios = (
            (
                "Ready to snuggle?",
                "yeah",
                "Mmm, come closer, baby. Let me make you comfortable.",
            ),
            (
                "Would you like to keep talking?",
                "No, I'm tired.",
                "Of course. Get some rest; we can talk later.",
            ),
            (
                "I was thinking about you.",
                "really?",
                "I mean it; you've been on my mind.",
            ),
            (
                "Would you like to pick a movie?",
                "hmm",
                "Take your time. We don't have to decide yet.",
            ),
        )
        client = app.test_client()

        for mode in ("casual", "yandere"):
            for previous_reply, user_reply, model_reply in scenarios:
                history.clear()
                history.extend([
                    {"role": "user", "content": "Let's spend some time together."},
                    {"role": "assistant", "content": previous_reply},
                ])
                with patch(
                    "app.ollama.chat",
                    return_value={"message": {"content": model_reply}},
                ) as chat:
                    response = client.post(
                        "/chat",
                        json={
                            "message": user_reply,
                            "language": "en",
                            "personalityMode": mode,
                        },
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["reply"], model_reply)
                messages = chat.call_args.kwargs["messages"]
                self.assertIn(
                    "interpret short replies in the context of the immediately preceding turn",
                    messages[0]["content"].lower(),
                )
                self.assertIn(
                    f"Active personality mode: {mode.title()}.",
                    messages[0]["content"],
                )
                self.assertEqual(
                    messages[-3:],
                    [
                        {"role": "user", "content": "Let's spend some time together."},
                        {"role": "assistant", "content": previous_reply},
                        {"role": "user", "content": user_reply},
                    ],
                )

    def test_bad_action_reply_retries_without_leaking_to_dialogue(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))

        for mode in ("casual", "yandere"):
            history.clear()
            history.extend([
                {"role": "user", "content": "I'm tired."},
                {
                    "role": "assistant",
                    "content": "How about we curl up together and watch some stars?",
                },
            ])
            replies = iter((
                "Ready to snuggle? pats your shoulder gently",
                "Mmm, come closer, baby. Let me make you comfortable.",
            ))
            with patch(
                "app.ollama.chat",
                side_effect=lambda **_: {
                    "message": {"content": next(replies)},
                },
            ) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "yeah",
                        "language": "en",
                        "personalityMode": mode,
                    },
                )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json["reply"],
                "Mmm, come closer, baby. Let me make you comfortable.",
            )
            self.assertEqual(chat.call_count, 2)
            self.assertEqual(history[-1]["content"], response.json["reply"])
            self.assertFalse(any(
                "pats your shoulder gently" in item["content"]
                for item in history
            ))

    def test_chat_accepts_mode_and_rejects_unknown_mode(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch(
            "app.ollama.chat",
            return_value={"message": {"content": "That caught me off guard, darling."}},
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={
                    "message": "I am interested in another girl",
                    "language": "en",
                    "personalityMode": "yandere",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Active personality mode: Yandere.",
            chat.call_args.kwargs["messages"][0]["content"],
        )
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[1]["role"], "assistant")

        invalid = app.test_client().post(
            "/chat",
            json={"message": "Hello", "personalityMode": "intense"},
        )
        self.assertEqual(invalid.status_code, 400)

    def test_recent_sentences_openings_and_reordered_replies_are_rejected(self):
        previous = [
            "There you are, baby. I was hoping you'd come say hi.",
            "Of course! Did you think I wouldn't notice my favorite person?",
        ]
        with patch("app.recent_assistant_replies", return_value=previous):
            self.assertTrue(is_repetitive_reply(
                "I was hoping you'd come say hi. There you are, baby.",
                personality_mode="yandere",
            ))
            self.assertTrue(is_repetitive_reply(
                "There you are, baby, I brought you something new to talk about.",
                personality_mode="yandere",
            ))
            self.assertTrue(is_repetitive_reply(
                "Of course! I was wondering what you'd say next.",
                personality_mode="yandere",
            ))
            self.assertFalse(is_repetitive_reply(
                "Oh, so confident today, aren't we? Come here, sweetheart.",
                personality_mode="yandere",
            ))

    def test_recent_questions_and_unbracketed_actions_are_rejected(self):
        previous = [
            "Let's find a cozy spot under the stars... pats your shoulder gently "
            "Ready to snuggle?"
        ]
        with patch("app.recent_assistant_replies", return_value=previous):
            self.assertTrue(is_repetitive_reply(
                "Ready to snuggle, sweetheart?",
                personality_mode="yandere",
            ))
            self.assertTrue(is_repetitive_reply(
                "Ready to snuggle? pats your shoulder gently",
                personality_mode="yandere",
            ))

    def test_repeated_model_draft_is_retried_without_entering_history(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        history.extend([
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": "There you are, baby. I was hoping you'd come say hi.",
            },
        ])
        calls = []
        replies = iter((
            "I was hoping you'd come say hi. There you are, baby.",
            "Oh, so confident today, aren't we? Come here, sweetheart.",
        ))

        def fake_chat(**kwargs):
            calls.append(kwargs["messages"])
            return {"message": {"content": next(replies)}}

        with patch("app.ollama.chat", side_effect=fake_chat):
            response = app.test_client().post(
                "/chat",
                json={
                    "message": "i know babe",
                    "language": "en",
                    "personalityMode": "yandere",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json["reply"],
            "Oh, so confident today, aren't we? Come here, sweetheart.",
        )
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][-1], {"role": "user", "content": "i know babe"})
        self.assertEqual(calls[1][-1], calls[0][-1])
        self.assertIn("do not narrate actions", calls[1][0]["content"].lower())
        self.assertFalse(any(
            "I was hoping you'd come say hi. There you are, baby." in item["content"]
            for item in calls[1][1:]
        ))
        self.assertEqual(
            [item["role"] for item in history],
            ["user", "assistant", "user", "assistant"],
        )

    def test_repeated_drafts_are_not_returned_after_all_retries(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        history.extend([
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "There you are, baby. I was hoping you'd come say hi."},
        ])
        with patch(
            "app.ollama.chat",
            return_value={
                "message": {
                    "content": "I was hoping you'd come say hi. There you are, baby.",
                },
            },
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "i know babe", "personalityMode": "yandere"},
            )

        self.assertEqual(chat.call_count, 3)
        self.assertNotIn("trouble finding the right words", response.json["reply"])
        self.assertIn("tell me", response.json["reply"].lower())
        self.assertEqual(
            history,
            [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "There you are, baby. I was hoping you'd come say hi."},
                {"role": "user", "content": "i know babe"},
                {
                    "role": "assistant",
                    "content": "I hear you. Tell me a little more about what's on your mind.",
                },
            ],
        )

    def test_contextual_fallback_handles_acceptance_and_refusal_in_both_modes(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        scenarios = (
            (
                "How about we curl up together?",
                "with pleasure",
                "Okay, I'm glad you said yes.",
            ),
            (
                "Ready to snuggle?",
                "yeah",
                "Okay, I'm glad you said yes.",
            ),
            (
                "Would you like to keep talking?",
                "I'm ready",
                "Okay, I'm glad you said yes.",
            ),
            (
                "Want to watch a movie together?",
                "No, not now",
                "Of course. We can leave it there; no pressure.",
            ),
        )
        client = app.test_client()

        for mode in ("casual", "yandere"):
            for invitation, answer, expected in scenarios:
                history.clear()
                history.extend([
                    {"role": "user", "content": "I'm tired."},
                    {"role": "assistant", "content": invitation},
                ])
                with patch(
                    "app.ollama.chat",
                    return_value={
                        "message": {
                            "content": "Ready to snuggle? pats your shoulder gently",
                        },
                    },
                ) as chat:
                    response = client.post(
                        "/chat",
                        json={
                            "message": answer,
                            "language": "en",
                            "personalityMode": mode,
                        },
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["reply"], expected)
                self.assertEqual(chat.call_count, 3)
                self.assertEqual(
                    history[-2:],
                    [
                        {"role": "user", "content": answer},
                        {"role": "assistant", "content": expected},
                    ],
                )

        history.clear()
        history.extend([
            {"role": "user", "content": "Я устал."},
            {"role": "assistant", "content": "Хочешь посмотреть звёзды?"},
        ])
        with patch(
            "app.ollama.chat",
            return_value={
                "message": {
                    "content": "Хочешь посмотреть звёзды? pats your shoulder gently",
                },
            },
        ):
            response = client.post(
                "/chat",
                json={
                    "message": "С удовольствием",
                    "language": "ru",
                    "personalityMode": "yandere",
                },
            )
        self.assertEqual(response.json["reply"], "Хорошо, я рада, что ты согласен.")

    def test_contextual_fallback_answers_gta_question_without_retry_text(self):
        response = contextual_fallback(
            "wanna join?, but i don't have Playstation console",
            [],
            "en",
        )
        self.assertEqual(
            response,
            "I'd love to play with you, but I don't have a PlayStation console.",
        )

    def test_contextual_fallback_answers_physical_request_without_retry_text(self):
        response = contextual_fallback(
            "like i need you to get top of on me",
            [],
            "en",
        )
        self.assertEqual(
            response,
            "I'm an AI, so I can't do anything physical, but I can keep the moment warm, romantic, and playful.",
        )

    def test_contextual_fallback_answers_interests_questions_directly(self):
        response = contextual_fallback(
            "can you tell me about your interests?",
            [],
            "en",
        )
        self.assertIn("games", response.lower())
        self.assertIn("music", response.lower())
        self.assertNotIn("add a little more detail", response.lower())

    def test_contextual_fallback_answers_bedtime_and_wife_proposals_in_each_mode(self):
        casual_bedtime = contextual_fallback(
            "how about we sleep now",
            [],
            "en",
            "casual",
        )
        yandere_bedtime = contextual_fallback(
            "i mean sleeping",
            [],
            "en",
            "yandere",
        )
        casual_proposal = contextual_fallback(
            "will you be my wife?",
            [],
            "en",
            "casual",
        )
        yandere_proposal = contextual_fallback(
            "will you be my wife?",
            [],
            "en",
            "yandere",
        )

        self.assertIn("call it a night", casual_bedtime)
        self.assertIn("all to myself", yandere_bedtime)
        self.assertIn("Yes", casual_proposal)
        self.assertIn("proud", yandere_proposal)
        self.assertNotEqual(casual_bedtime, yandere_bedtime)
        self.assertNotEqual(casual_proposal, yandere_proposal)

    def test_generic_clarification_deflections_are_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I hear you. Tell me a little more about what's on your mind."
        ))
        self.assertTrue(is_repetitive_reply(
            "I want to give you a good answer. Could you add a little more detail?"
        ))

    def test_generic_model_replies_fall_back_to_mode_aware_bedtime_response(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        for mode, expected in (
            ("casual", "call it a night"),
            ("yandere", "all to myself"),
        ):
            history.clear()
            with patch(
                "app.ollama.chat",
                return_value={
                    "message": {
                        "content": (
                            "I hear you. Tell me a little more about what's on your mind."
                        ),
                    },
                },
            ) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "how about we sleep now",
                        "language": "en",
                        "personalityMode": mode,
                    },
                )

            self.assertEqual(response.status_code, 200)
            self.assertIn(expected, response.json["reply"])
            self.assertEqual(chat.call_count, 3)

    def test_malformed_json_is_logged_separately_before_generic_fallback(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        malformed = {"message": {"content": '{"emotion":"happy","reply":'}}

        with self.assertLogs("app", level="WARNING") as logs:
            with patch("app.ollama.chat", return_value=malformed) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={"message": "I'm ready", "personalityMode": "yandere"},
                )

        self.assertEqual(chat.call_count, 3)
        self.assertEqual(
            response.json["reply"],
            "I hear you. Tell me a little more about what's on your mind.",
        )
        self.assertIn("Ollama returned malformed JSON", "\n".join(logs.output))
        self.assertIn("Ollama returned an empty reply", "\n".join(logs.output))
        self.assertEqual(
            history,
            [
                {"role": "user", "content": "I'm ready"},
                {
                    "role": "assistant",
                    "content": "I hear you. Tell me a little more about what's on your mind.",
                },
            ],
        )

    def test_ten_turns_preserve_context_and_mode_without_repeated_replies(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        turns = (
            "hi there, how are you?",
            "really?",
            "i know babe",
            "I had a tiring day",
            "What are you thinking?",
            "I talked to another girl today",
            "Does that make you jealous?",
            "Maybe I like being your favorite",
            "What should I eat tonight?",
            "Good night",
        )
        responses = {
            "casual": (
                "Hey, nice to see you. What are you up to?",
                "Really? I promise I noticed you right away.",
                "So confident today, aren't you?",
                "That sounds exhausting; did you get a chance to rest?",
                "I was wondering how your day went.",
                "Oh, how did you meet her? I want to hear about it.",
                "A tiny bit, but I'm not going to make a big deal of it.",
                "I can see why you'd enjoy that. You've got a mischievous streak.",
                "Something warm sounds good after a long day.",
                "Sleep well; talk to me tomorrow.",
            ),
            "yandere": (
                "You're here, sweetheart. I was starting to miss your attention.",
                "Really? Of course I noticed you right away, silly.",
                "Getting bold with me, are you?",
                "Come closer, baby. That sounds like a rough day.",
                "I was thinking about how much I like having you around.",
                "Another girl? Hmph, tell me what happened.",
                "Maybe I'm a little jealous; you know I want to be your favorite.",
                "Then remind me I'm still the one you choose.",
                "Let's pick something cozy, and save me a bite.",
                "Good night, darling. Come back to me tomorrow.",
            ),
        }
        turn_numbers = {message: index for index, message in enumerate(turns)}
        client = app.test_client()

        for mode, mode_responses in responses.items():
            history.clear()
            attempts = {}

            def fake_chat(**kwargs):
                messages = kwargs["messages"]
                latest = messages[-1]
                self.assertEqual(latest["role"], "user")
                turn_index = turn_numbers[latest["content"]]
                self.assertIn(
                    f"Active personality mode: {mode.title()}.",
                    messages[0]["content"],
                )
                mode_profile = (
                    "mild and affectionate"
                    if mode == "casual"
                    else "more confident"
                )
                self.assertIn(mode_profile, messages[0]["content"])

                prior = messages[1:-1]
                self.assertEqual(
                    [item["role"] for item in prior],
                    ["user", "assistant"] * (len(prior) // 2),
                )
                prior_assistant = [
                    parse_reply(item["content"])[0]
                    for item in prior
                    if item["role"] == "assistant"
                ]
                self.assertEqual(
                    len(prior_assistant),
                    len({item.casefold() for item in prior_assistant}),
                )
                self.assertEqual(
                    sum(item["role"] == "user" and item["content"] == latest["content"]
                        for item in messages[1:]),
                    1,
                )

                attempts[turn_index] = attempts.get(turn_index, 0) + 1
                if turn_index == 4 and attempts[turn_index] == 1:
                    first_sentences = [
                        re.split(r"(?<=[.!?])\s+", reply.strip())[0]
                        for reply in mode_responses[:2]
                    ]
                    return {
                        "message": {
                            "content": " ".join(reversed(first_sentences)),
                        },
                    }
                return {"message": {"content": mode_responses[turn_index]}}

            with patch("app.ollama.chat", side_effect=fake_chat) as chat:
                for turn_index, message in enumerate(turns):
                    response = client.post(
                        "/chat",
                        json={
                            "message": message,
                            "language": "en",
                            "personalityMode": mode,
                        },
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(
                        response.json["reply"],
                        mode_responses[turn_index],
                    )

            self.assertEqual(chat.call_count, 11)
            self.assertEqual(
                [item["role"] for item in history],
                ["user", "assistant"] * 8,
            )
            final_replies = [
                parse_reply(item["content"])[0]
                for item in history
                if item["role"] == "assistant"
            ]
            self.assertEqual(
                len(final_replies),
                len({item.casefold() for item in final_replies}),
            )

    def test_personality_picker_persists_and_sends_selected_mode(self):
        html = Path("templates/index.html").read_text(encoding="utf-8")
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")
        self.assertIn('id="personality-mode"', html)
        self.assertIn('<option value="casual" selected>Casual</option>', html)
        self.assertIn("mila-personality-mode", script)
        self.assertIn("localStorage.setItem(PERSONALITY_MODE_STORAGE_KEY", script)
        self.assertIn("personalityMode: personalityModeSelect.value", script)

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
        self.assertIn(response.json["reply"], (
            "Hi, darling. Good to hear from you.",
            "Hey baby, what's on your mind?",
            "Hello, sweetheart. Happy to see you.",
            "Hi there, love. How are you doing?",
            "Hey honey, nice to catch you.",
        ))

    def test_bare_greetings_rotate_and_do_not_repeat(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch("app.ollama.chat") as chat:
            first = app.test_client().post(
                "/chat",
                json={"message": "hi", "language": "en"},
            )
            second = app.test_client().post(
                "/chat",
                json={"message": "hello", "language": "en"},
            )

        chat.assert_not_called()
        self.assertNotEqual(first.json["reply"], second.json["reply"])

    def test_same_bare_greeting_uses_selected_personality_mode(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch("app.ollama.chat") as chat:
            casual = app.test_client().post(
                "/chat",
                json={"message": "hi", "personalityMode": "casual"},
            )
            yandere = app.test_client().post(
                "/chat",
                json={"message": "hi", "personalityMode": "yandere"},
            )

        chat.assert_not_called()
        self.assertNotEqual(casual.json["reply"], yandere.json["reply"])
        self.assertIn("hoping", yandere.json["reply"].lower())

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

    def test_unprompted_all_day_waiting_claim_is_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I've been waiting for you to say that all day."
        ))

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
        self.assertIn("do not narrate gestures or physical actions", normalized_prompt)

    def test_action_text_and_repeated_missed_phrase_are_rejected(self):
        self.assertTrue(is_repetitive_reply(
            "I missed you, baby! giggles What made you miss me so much?"
        ))
        self.assertTrue(is_repetitive_reply(
            "Ready to snuggle? pats your shoulder gently"
        ))
        with patch(
            "app.recent_assistant_replies",
            return_value=["I missed you, baby! What made you miss me?"],
        ):
            self.assertTrue(is_repetitive_reply(
                "I missed you, baby! How's your day?"
            ))

    def test_structured_response_parsing_rejects_bad_json_and_ignores_actions(self):
        malformed = {"message": {"content": '{"emotion":"happy","reply":'}}
        with self.assertLogs("app", level="WARNING") as logs:
            self.assertEqual(get_reply_content(malformed), "")
        self.assertIn("malformed JSON", logs.output[0])

        response = {
            "message": {
                "content": (
                    '{"emotion":"happy","reply":"That sounds lovely.",'
                    '"action":"run_arbitrary_animation"}'
                ),
            },
        }
        self.assertEqual(
            get_reply_content(response),
            "[happy] That sounds lovely.",
        )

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

    def test_yandere_mode_allows_more_frequent_affectionate_pet_names(self):
        with patch(
            "app.recent_assistant_replies",
            return_value=["I missed you, baby."],
        ):
            self.assertTrue(is_repetitive_reply("Good to see you, darling."))
            self.assertFalse(is_repetitive_reply(
                "Good to see you, darling.",
                personality_mode="yandere",
            ))

    def test_affectionate_personality_preserves_catgirl_identity(self):
        prompt = SYSTEM_PROMPT.lower()
        self.assertIn("cheerful, playful anime-style catgirl", prompt)
        self.assertIn("best friend of ten years", prompt)
        self.assertIn("romantic girlfriend", prompt)
        self.assertIn("catgirl friend", prompt)

    def test_cute_jealousy_behavior_is_in_prompt(self):
        casual = " ".join(CASUAL_PERSONALITY_PROMPT.lower().split())
        yandere = " ".join(YANDERE_PERSONALITY_PROMPT.lower().split())
        self.assertIn("jealousy", casual)
        self.assertIn("mild and affectionate", casual)
        self.assertNotIn("don't talk to me again", casual)
        self.assertIn("clingy, affectionate, romantically jealous", yandere)
        self.assertIn("playfully seductive", yandere)
        self.assertIn("double meanings", yandere)
        self.assertIn("mildly naughty innuendo", yandere)
        self.assertIn("gently take the lead", yandere)
        self.assertIn("react with cute mock-serious jealousy", yandere)
        self.assertIn("never make demands about who he may speak to", yandere)

    def test_sleep_and_wife_requests_have_direct_in_character_guidance(self):
        normalized_prompt = " ".join(SYSTEM_PROMPT.lower().split())
        self.assertIn("respond to the bedtime invitation", normalized_prompt)
        self.assertIn("accept warmly and proudly", normalized_prompt)
        self.assertIn("bedtime invitation with playful enthusiasm", YANDERE_PERSONALITY_PROMPT.lower())

    def test_suggestive_flirting_is_exclusive_to_yandere_mode(self):
        casual = CASUAL_PERSONALITY_PROMPT.lower()
        yandere = YANDERE_PERSONALITY_PROMPT.lower()
        common = " ".join(SYSTEM_PROMPT.lower().split())

        for term in ("seductive", "naughty", "dirty-minded", "double meaning"):
            self.assertNotIn(term, casual)
            self.assertIn(term, common)
        self.assertIn("belong only to yandere mode", common)
        self.assertIn("never use that style in casual mode", common)
        self.assertIn("mildly naughty innuendo", yandere)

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
