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
    extract_and_save_memories,
    get_reply_content,
    history,
    is_repetitive_reply,
    contextual_fallback,
    parse_reply,
    parse_memory_extraction,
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
        self.assertIn('<option value="uz">O\'zbekcha</option>', settings_markup)
        self.assertIn('id="personality-mode"', settings_markup)
        self.assertIn('id="story-mode"', settings_markup)
        self.assertIn('id="story-mode-status"', settings_markup)
        self.assertNotIn("Safe Mode", settings_markup)
        self.assertIn('id="character-library-grid"', settings_markup)
        css = Path("static/css/style.css").read_text(encoding="utf-8")
        self.assertIn("msg-action-text", css)
        self.assertNotIn('id="language-select"', html.split('id="prompt-form"', 1)[1])
        self.assertIn("settingsTrigger.addEventListener(\"click\", openSettingsPanel)", script)
        self.assertIn("localStorage.setItem(STORY_MODE_STORAGE_KEY", script)
        self.assertNotIn("safeMode", script)
        self.assertIn('"uz-UZ"', script)
        self.assertIn('"Xabar yozing..."', script)
        self.assertIn("rolePlayMode: storyModeToggle.checked", script)
        self.assertNotIn("safeMode", script)
        self.assertIn("rolePlayStart: true", script)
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
        self.assertIn(
            "Respond only in natural, fluent Uzbek using the modern Latin alphabet.",
            build_chat_messages("uz")[0]["content"],
        )

    def test_story_mode_is_opt_in_and_uses_selected_character_name(self):
        ordinary = build_chat_messages("en", "casual")[0]["content"]
        story = build_chat_messages(
            "en",
            "casual",
            role_play_mode=True,
            character_name="Mia",
        )[0]["content"]

        self.assertNotIn("Story Mode is ON.", ordinary)
        self.assertIn("Story Mode is ON.", story)
        self.assertIn("Continue a light, wholesome scene with Mia", story)
        self.assertIn("one short action in *asterisks*", story)
        self.assertIn("Keep the scene nonsexual", story)

    def test_mature_mode_is_opt_in_and_stays_nonexplicit(self):
        ordinary = build_chat_messages("en", "casual")[0]["content"]
        mature = build_chat_messages(
            "en",
            "casual",
            mature_mode=True,
        )[0]["content"]

        self.assertNotIn("Mature Mode is ON.", ordinary)
        self.assertIn("Mature Mode is ON.", mature)
        self.assertIn("suggestive adult flirting", mature)
        self.assertIn("Never describe explicit sexual acts", mature)

    def test_mature_mode_toggle_is_persistent_and_sent_to_chat(self):
        html = Path("templates/index.html").read_text(encoding="utf-8")
        script = Path("static/js/avatar.js").read_text(encoding="utf-8")

        self.assertIn('id="mature-mode"', html)
        self.assertIn("mila-mature-mode", script)
        self.assertIn("matureMode: matureModeToggle.checked", script)

    def test_story_start_uses_selected_character_and_hides_internal_prompt(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        model_reply = (
            '{"emotion":"happy","reply":"*Mia settles onto the living-room couch, smoothing the blanket across her knees. '
            'She sets her phone aside and glances toward the rain tapping softly at the window.* '
            '\\"Hi, babe. How are you?\\""}'
        )

        with patch("app.selected_character_name", return_value="Mia"):
            with patch(
                "app.groq.chat.completions.create",
                return_value={"message": {"content": model_reply}},
            ) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "",
                        "language": "en",
                        "personalityMode": "casual",
                        "rolePlayMode": True,
                        "rolePlayStart": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["rolePlayMode"])
        self.assertEqual(
            response.json["reply"],
            "*Mia settles onto the living-room couch, smoothing the blanket across her knees. "
            "She sets her phone aside and glances toward the rain tapping softly at the window.* "
            "\"Hi, babe. How are you?\"",
        )
        self.assertIn(
            "Continue a light, wholesome scene with Mia",
            chat.call_args.kwargs["messages"][0]["content"],
        )
        self.assertTrue(history[0]["hidden"])
        self.assertTrue(history[1]["rolePlayMode"])

        restored = app.test_client().get("/history").json["messages"]
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0]["content"], response.json["reply"])
        self.assertTrue(restored[0]["rolePlayMode"])

        with patch(
            "app.groq.chat.completions.create",
            return_value={
                "message": {
                    "content": (
                        '{"emotion":"happy","reply":"*Mia leans back against the couch, letting her shoulders relax. '
                        'She studies your expression while the soft room light settles around you both in the quiet evening.* '
                        '\\"I missed you, darling.\\""}'
                    ),
                },
            },
        ) as chat:
            continuation = app.test_client().post(
                "/chat",
                json={
                    "message": "I smile and sit beside you.",
                    "language": "en",
                    "personalityMode": "casual",
                    "rolePlayMode": True,
                },
            )

        self.assertEqual(continuation.status_code, 200)
        self.assertTrue(continuation.json["rolePlayMode"])
        self.assertIn(
            "Story Mode is ON.",
            chat.call_args.kwargs["messages"][0]["content"],
        )
        self.assertEqual(
            chat.call_args.kwargs["messages"][-1]["content"],
            "I smile and sit beside you.",
        )

    def test_story_mode_requires_boolean_and_start_requires_enabled_mode(self):
        client = app.test_client()
        invalid_mode = client.post(
            "/chat",
            json={"message": "Hello", "rolePlayMode": "yes"},
        )
        disabled_start = client.post(
            "/chat",
            json={"message": "", "rolePlayStart": True},
        )

        self.assertEqual(invalid_mode.status_code, 400)
        self.assertEqual(disabled_start.status_code, 400)

    def test_story_start_fallback_is_short_and_separates_action_and_dialogue(self):
        response = contextual_fallback(
            "",
            [],
            "en",
            role_play_mode=True,
            role_play_start=True,
            character_name="Mia",
        )

        self.assertIn("*Mia looks up from her phone", response)
        self.assertIn('"Hi, babe. How are you?"', response)

    def test_story_mode_accepts_a_short_reply_without_retrying(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        reply = {
            "message": {
                "content": '{"emotion":"happy","reply":"*Mia smiles.* \\"Hi, there.\\""}',
            },
        }

        with patch("app.selected_character_name", return_value="Mia"):
            with patch("app.groq.chat.completions.create", return_value=reply) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "I had a long day.",
                        "language": "en",
                        "rolePlayMode": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 1)
        self.assertEqual(response.json["reply"], '*Mia smiles.* "Hi, there."')

    def test_story_mode_ready_fallback_answers_directly(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        short_reply = {
            "message": {
                "content": '{"emotion":"neutral","reply":""}',
            },
        }

        with patch("app.selected_character_name", return_value="Mia"):
            with patch("app.groq.chat.completions.create", return_value=short_reply):
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "So whatever, are you ready?",
                        "language": "en",
                        "rolePlayMode": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertIn("I’m ready", response.json["reply"])
        self.assertNotIn("18 or older", response.json["reply"])
        self.assertNotIn("Could you add a little more detail?", response.json["reply"])

    def test_story_mode_makes_one_model_request(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        model_reply = {
            "message": {
                "content": (
                    '{"emotion":"neutral","reply":"*Mia gives a small nod.* '
                    '\\"Sure thing, darling.\\""}'
                ),
            },
        }

        with patch("app.selected_character_name", return_value="Mia"):
            with patch("app.groq.chat.completions.create", return_value=model_reply) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "yeah kinda",
                        "language": "en",
                        "rolePlayMode": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 1)
        self.assertIn('"Sure thing, darling."', response.json["reply"])
        self.assertEqual(chat.call_args.kwargs["max_tokens"], 160)
        self.assertEqual(
            set(chat.call_args.kwargs),
            {"model", "messages", "temperature", "max_tokens"},
        )

    def test_story_mode_tired_fallback_is_brief_and_empathetic(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        plain_reply = {
            "message": {
                "content": '{"emotion":"neutral","reply":""}',
            },
        }

        with patch("app.selected_character_name", return_value="Mia"):
            with patch("app.groq.chat.completions.create", return_value=plain_reply) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "I don't know, I'm just tired.",
                        "language": "en",
                        "rolePlayMode": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 1)
        self.assertTrue(response.json["reply"].startswith("*Mia "))
        self.assertIn("slow down", response.json["reply"])
        self.assertIn("company quietly", response.json["reply"])

    def test_story_mode_does_not_echo_i_missed_you_too(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        repetitive_reply = {
            "message": {
                "content": (
                    '{"emotion":"happy","reply":"*Mia shifts toward the couch, '
                    'smoothing the blanket beside her. She looks at you with a '
                    'warm smile as the quiet room settles around you both.* '
                    '\\"I missed you too, darling!\\""}'
                ),
            },
        }

        with patch("app.selected_character_name", return_value="Mia"):
            with patch("app.groq.chat.completions.create", return_value=repetitive_reply) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "Yeah, I missed you too *comes over to you*",
                        "language": "en",
                        "rolePlayMode": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 1)
        self.assertIn("That means a lot, love.", response.json["reply"])
        self.assertNotIn("I missed you too", response.json["reply"])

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
                    "app.groq.chat.completions.create",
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
                "app.groq.chat.completions.create",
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
            "app.groq.chat.completions.create",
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

        with patch("app.groq.chat.completions.create", side_effect=fake_chat):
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
            "app.groq.chat.completions.create",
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
        self.assertNotIn("what's on your mind", response.json["reply"].lower())
        self.assertEqual(
            history,
            [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "There you are, baby. I was hoping you'd come say hi."},
                {"role": "user", "content": "i know babe"},
                {
                    "role": "assistant",
                    "content": "Got it. I'll keep that in mind.",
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
                    "app.groq.chat.completions.create",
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
            "app.groq.chat.completions.create",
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

    def test_contextual_fallback_answers_flirtation_without_ai_disclaimer(self):
        for message in (
            "Bro, I wanna eat you out.",
            "Okay, but I'll do it anyways.",
        ):
            with self.subTest(message=message):
                response = contextual_fallback(message, [], "en")
                self.assertIn("bold offer", response)
                self.assertNotIn("I'm an AI", response)
                self.assertNotIn("physical body", response)
                self.assertNotIn("physically interact", response)

    def test_flirtatious_ai_disclaimer_is_rejected_and_retried(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        replies = iter((
            "I'm an AI, so I don't have a physical body.",
            "Oh, that's bold, baby. Try charming me instead.",
        ))

        with patch(
            "app.groq.chat.completions.create",
            side_effect=lambda **_: {
                "message": {"content": next(replies)},
            },
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={
                    "message": "Bro, I wanna eat you out.",
                    "language": "en",
                    "personalityMode": "casual",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 2)
        self.assertEqual(
            response.json["reply"],
            "Oh, that's bold, baby. Try charming me instead.",
        )
        self.assertNotIn("I'm an AI", response.json["reply"])

    def test_flirtation_prompt_preserves_personality_and_avoids_disclaimers(self):
        casual = " ".join(CASUAL_PERSONALITY_PROMPT.lower().split())
        yandere = " ".join(YANDERE_PERSONALITY_PROMPT.lower().split())
        common = " ".join(SYSTEM_PROMPT.lower().split())

        self.assertIn("playful communication", common)
        self.assertIn("do not automatically use ai disclaimers", common)
        self.assertIn("do not claim real-world physical experiences", common)
        self.assertIn("redirect naturally", common)
        self.assertIn("flirt and tease occasionally", casual)
        self.assertIn("more confident", yandere)
        self.assertIn("flirtatious", yandere)

    def test_contextual_fallback_answers_interests_questions_directly(self):
        response = contextual_fallback(
            "can you tell me about your interests?",
            [],
            "en",
        )
        self.assertIn("games", response.lower())
        self.assertIn("music", response.lower())
        self.assertNotIn("add a little more detail", response.lower())

    def test_contextual_fallback_answers_questions_about_the_character(self):
        for question in (
            "i wanna know about you",
            "i mean every inch of you",
            "tell me everything about yourself",
        ):
            response = contextual_fallback(question, [], "en")
            self.assertIn("curious and playful", response)
            self.assertIn("fictional character", response)
            self.assertNotIn("*", response)

    def test_self_description_questions_reject_evasive_replies(self):
        evasive_reply = (
            "I'm good, baby! Just thinking about you makes my heart go "
            "pitter-patter. How was your day, my dear?"
        )
        self.assertTrue(
            is_repetitive_reply(
                evasive_reply,
                user_message="I'm good, but I wanna know about you.",
            )
        )

    def test_self_description_question_uses_direct_fallback_after_evasive_drafts(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        evasive_reply = {
            "message": {
                "content": (
                    "I'm good, baby! Just thinking about you makes my heart go "
                    "pitter-patter. How was your day, my dear?"
                ),
            },
        }

        with patch("app.groq.chat.completions.create", return_value=evasive_reply) as chat:
            response = app.test_client().post(
                "/chat",
                json={
                    "message": "I'm good, but I wanna know about you.",
                    "language": "en",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 3)
        self.assertIn("curious and playful", response.json["reply"])
        self.assertIn("fictional character", response.json["reply"])
        self.assertNotIn("How was your day", response.json["reply"])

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

    def test_generic_fallback_does_not_ask_what_is_on_the_users_mind(self):
        response = contextual_fallback("okay", [], "en")

        self.assertEqual(response, "Got it. I'll keep that in mind.")
        self.assertFalse(is_repetitive_reply(response))
        self.assertNotIn("what's on your mind", response.lower())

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
                "app.groq.chat.completions.create",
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
            with patch("app.groq.chat.completions.create", return_value=malformed) as chat:
                response = app.test_client().post(
                    "/chat",
                    json={"message": "I'm ready", "personalityMode": "yandere"},
                )

        self.assertEqual(chat.call_count, 3)
        self.assertEqual(
            response.json["reply"],
            "Got it. I'll keep that in mind.",
        )
        self.assertIn("Groq returned malformed JSON", "\n".join(logs.output))
        self.assertIn("Groq returned an empty reply", "\n".join(logs.output))
        self.assertEqual(
            history,
            [
                {"role": "user", "content": "I'm ready"},
                {
                    "role": "assistant",
                    "content": "Got it. I'll keep that in mind.",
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

            with patch("app.groq.chat.completions.create", side_effect=fake_chat) as chat:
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

        with patch("app.groq.chat.completions.create") as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "hi", "language": "en"},
            )

        chat.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.json["reply"], (
            "Hi, darling. Good to hear from you.",
            "Hey baby, good to see you.",
            "Hello, sweetheart. Happy to see you.",
            "Hi there, love. How are you doing?",
            "Hey honey, nice to catch you.",
        ))

    def test_bare_greetings_rotate_and_do_not_repeat(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch("app.groq.chat.completions.create") as chat:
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

        with patch("app.groq.chat.completions.create") as chat:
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
            "app.groq.chat.completions.create",
            return_value={"message": {"content": "Привет!"}},
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "Hello", "language": "ru"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["language"], "ru")
        self.assertIn("Respond only in Russian.", chat.call_args.kwargs["messages"][0]["content"])

    def test_chat_accepts_uzbek_and_includes_uzbek_language_instruction(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch(
            "app.groq.chat.completions.create",
            return_value={"message": {"content": "Salom, azizim."}},
        ) as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "Hello", "language": "uz"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["language"], "uz")
        self.assertIn(
            "Respond only in natural, fluent Uzbek",
            chat.call_args.kwargs["messages"][0]["content"],
        )

    def test_uzbek_bare_greeting_uses_uzbek_reply_without_model_call(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()

        with patch("app.groq.chat.completions.create") as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "Salom", "language": "uz"},
            )

        chat.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertIn("Salom", response.json["reply"])

    def test_uzbek_contextual_fallbacks_stay_in_uzbek(self):
        games_reply = contextual_fallback("Can we play GTA?", [], "uz")
        interests_reply = contextual_fallback("What are your interests?", [], "uz")
        generic_reply = contextual_fallback("Okay", [], "uz")
        bedtime_reply = contextual_fallback("Uxlashga ketaylik", [], "uz")
        scene_reply = contextual_fallback(
            "",
            [],
            "uz",
            role_play_mode=True,
            role_play_start=True,
            character_name="Mia",
        )

        self.assertIn("o‘yinlarni", games_reply)
        self.assertIn("xayoliy", interests_reply)
        self.assertEqual(generic_reply, "Tushundim, buni yodda tutaman.")
        self.assertIn("xayrli tun", bedtime_reply)
        self.assertIn("Mia", scene_reply)
        self.assertIn("Salom, jonim", scene_reply)
        self.assertTrue(scene_reply.startswith("*Mia"))

    def test_uzbek_short_answers_follow_the_previous_invitation(self):
        accepted = contextual_fallback(
            "Ha",
            ["Men bilan qolishni xohlaysanmi?"],
            "uz",
        )
        declined = contextual_fallback(
            "Hozir emas",
            ["Men bilan qolishni xohlaysanmi?"],
            "uz",
        )

        self.assertIn("xursandman", accepted)
        self.assertIn("shart emas", declined)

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
        malformed = {
            "choices": [
                {"message": {"content": '{"emotion":"happy","reply":'}}
            ]
        }
        with self.assertLogs("app", level="WARNING") as logs:
            self.assertEqual(get_reply_content(malformed), "")
        self.assertIn("malformed JSON", logs.output[0])

        response = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"emotion":"happy","reply":"That sounds lovely.",'
                            '"action":"run_arbitrary_animation"}'
                        ),
                    },
                }
            ],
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
        self.assertIn("playful, affectionate girlfriend nickname", normalized_prompt)
        self.assertIn("accept it warmly and naturally", normalized_prompt)
        self.assertIn("do not correct him", normalized_prompt)
        self.assertIn("not to the affectionate nickname", normalized_prompt)
        self.assertIn("asks you to be his mommy", normalized_prompt)
        self.assertIn("stay his affectionate", normalized_prompt)

    def test_mommy_nickname_rejects_parental_disclaimers_and_stock_reassurance(self):
        response = (
            "I know, my love, and I'm your girlfriend who takes care of you, "
            "not your mommy. But I'm always here for you."
        )
        self.assertTrue(
            is_repetitive_reply(response, user_message="I know mommy")
        )
        self.assertTrue(is_repetitive_reply("I'm always here for you."))

    def test_mommy_nickname_fallback_accepts_it_as_affectionate(self):
        response = contextual_fallback("I know mommy", [], "en")
        requested_nickname = contextual_fallback("Be my mommy", [], "en")
        self.assertIn("cute nickname", response)
        self.assertIn("girlfriend", response)
        self.assertNotIn("not your mommy", response)
        self.assertIn("cute nickname", requested_nickname)

    def test_mommy_nickname_chat_uses_fallback_instead_of_denial(self):
        original = history.copy()
        self.addCleanup(lambda: (history.clear(), history.extend(original)))
        history.clear()
        model_reply = {
            "message": {
                "content": (
                    "I know, my love, and I'm your girlfriend who takes care of "
                    "you, not your mommy. But I'm always here for you."
                ),
            },
        }

        with patch("app.groq.chat.completions.create", return_value=model_reply) as chat:
            response = app.test_client().post(
                "/chat",
                json={"message": "I know mommy", "language": "en"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(chat.call_count, 3)
        self.assertIn("cute nickname", response.json["reply"])
        self.assertNotIn("not your mommy", response.json["reply"])
        self.assertNotIn("always here for you", response.json["reply"])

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
        self.assertIn("nonsexual and non-explicit", yandere)
        self.assertIn("gently take the lead", yandere)
        self.assertIn("react with cute mock-serious jealousy", yandere)
        self.assertIn("never make demands about who he may speak to", yandere)

    def test_sleep_and_wife_requests_have_direct_in_character_guidance(self):
        normalized_prompt = " ".join(SYSTEM_PROMPT.lower().split())
        self.assertIn("respond to the bedtime invitation", normalized_prompt)
        self.assertIn("accept warmly and proudly", normalized_prompt)
        self.assertIn("bedtime invitation with playful enthusiasm", YANDERE_PERSONALITY_PROMPT.lower())

    def test_story_and_personality_prompts_do_not_enable_adult_content(self):
        casual = CASUAL_PERSONALITY_PROMPT.lower()
        yandere = " ".join(YANDERE_PERSONALITY_PROMPT.lower().split())
        common = " ".join(SYSTEM_PROMPT.lower().split())

        self.assertNotIn("sexual", casual)
        self.assertIn("nonsexual and non-explicit", yandere)
        self.assertIn("use action narration only when story mode is enabled", common)
        self.assertNotIn("safe mode", common)

    def test_story_mode_prompt_is_short_and_nonsexual(self):
        ordinary = " ".join(
            build_chat_messages("en", "yandere")[0]["content"].lower().split()
        )
        story = " ".join(
            build_chat_messages(
                "en",
                "casual",
                role_play_mode=True,
            )[0]["content"].lower().split()
        )

        self.assertNotIn("story mode is on", ordinary)
        self.assertIn("story mode is on", story)
        self.assertIn("one short action", story)
        self.assertIn("keep the scene nonsexual", story)
        self.assertNotIn("18+", story)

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
        with patch("app.groq.chat.completions.create", side_effect=lambda **kwargs: next(replies)):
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

    def test_practical_requests_keep_mila_in_companion_mode(self):
        prompt = build_chat_messages("en", "casual")[0]["content"].lower()
        mature_prompt = build_chat_messages(
            "en",
            "casual",
            mature_mode=True,
        )[0]["content"].lower()

        self.assertIn("not a general-purpose ai assistant", prompt)
        self.assertIn("playfully refuse or tease", prompt)
        self.assertIn("offer emotional company", prompt)
        self.assertIn("do not automatically offer python scripts", prompt)
        self.assertIn("generic ai disclaimers", prompt)
        self.assertIn("explicitly asks for serious assistance", prompt)
        self.assertNotIn("mature mode is on", prompt)
        self.assertIn("mature mode is on", mature_prompt)
        self.assertIn("do not automatically offer python scripts", mature_prompt)

    def test_saved_memories_are_limited_and_added_to_system_context(self):
        memories = [
            {
                "category": "preference",
                "memory_key": f"item_{index}",
                "memory_value": f"value {index}",
            }
            for index in range(21)
        ]

        with patch("app.get_memories", return_value=memories):
            prompt = build_chat_messages("en", "casual")[0]["content"]

        self.assertIn("Saved personal memories about the user", prompt)
        self.assertIn("preference/item_0: value 0", prompt)
        self.assertIn("preference/item_19: value 19", prompt)
        self.assertNotIn("preference/item_20: value 20", prompt)
        self.assertIn("Ask a natural getting-to-know-you question", prompt)

    def test_memory_extraction_saves_explicit_fact_and_updates_existing_key(self):
        response = {
            "message": {
                "content": (
                    '{"memories":[{"category":"preference","key":"favorite_color",'
                    '"value":"blue"}]}'
                ),
            },
        }

        with patch("app.get_memories", return_value=[]):
            with patch("app.groq.chat.completions.create", return_value=response):
                with patch("app.save_memory") as save:
                    extract_and_save_memories("My favorite color is blue.")

        save.assert_called_once_with(
            "preference",
            "favorite_color",
            "blue",
        )

    def test_chat_automatically_runs_memory_extraction(self):
        response = {
            "message": {
                "content": '{"emotion":"neutral","reply":"Blue is a lovely choice."}',
            },
        }

        with patch("app.groq.chat.completions.create", return_value=response):
            with patch("app.extract_and_save_memories") as extract:
                chat_response = app.test_client().post(
                    "/chat",
                    json={
                        "message": "My favorite color is blue.",
                        "language": "en",
                    },
                )

        self.assertEqual(chat_response.status_code, 200)
        extract.assert_called_once_with(
            "My favorite color is blue.",
            False,
        )

    def test_invalid_memory_extraction_is_rejected(self):
        invalid_payloads = (
            "not json",
            '{"memories": "blue"}',
            '{"memories":[{"category":"preference","key":"favorite_color"}]}',
            '{"memories":[{"category":"secret","key":"password","value":"1234"}]}',
            '{"memories":[{"category":"preference","key":"api_key","value":"abc"}]}',
            '{"memories":[{"category":"preference","key":"favorite_color","value":"password: abc"}]}',
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                self.assertEqual(parse_memory_extraction(payload), [])

    def test_roleplay_content_is_not_extracted_as_personal_memory(self):
        with patch("app.groq.chat.completions.create") as chat:
            extract_and_save_memories(
                "My favorite color is blue, but in this story I am a knight.",
                role_play_mode=True,
            )

        chat.assert_not_called()

    def test_tentative_statements_are_not_extracted_as_personal_memory(self):
        with patch("app.groq.chat.completions.create") as chat:
            extract_and_save_memories("Maybe I like being your favorite.")

        chat.assert_not_called()

    def test_memory_routes_can_inspect_and_delete_memories(self):
        memories = [{
            "category": "identity",
            "memory_key": "nickname",
            "memory_value": "Alex",
        }]

        with patch("app.get_memories", return_value=memories):
            response = app.test_client().get("/memories")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["memories"], memories)

        with patch("app.delete_memory", return_value=True) as delete:
            deleted = app.test_client().delete("/memories/identity/nickname")

        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json["ok"])
        delete.assert_called_once_with("identity", "nickname")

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
