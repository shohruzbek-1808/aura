import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_store import (
    delete_memory,
    get_memories,
    initialize_memory,
    save_memory,
)


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        self.database_path = Path(self.temp_directory.name) / "memory.db"
        self.database_patch = patch(
            "memory_store.DB_PATH",
            self.database_path,
        )
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)
        initialize_memory()

    def test_save_update_retrieve_and_delete_memory(self):
        self.assertTrue(save_memory("preference", "favorite_color", "blue"))
        self.assertTrue(save_memory("preference", "favorite_color", "green"))

        memories = get_memories()
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["category"], "preference")
        self.assertEqual(memories[0]["memory_key"], "favorite_color")
        self.assertEqual(memories[0]["memory_value"], "green")

        self.assertTrue(delete_memory("PREFERENCE", "favorite_color"))
        self.assertEqual(get_memories(), [])
        self.assertFalse(delete_memory("preference", "favorite_color"))

    def test_invalid_and_sensitive_memories_are_rejected(self):
        self.assertFalse(save_memory("", "favorite_color", "blue"))
        self.assertFalse(save_memory("preference", "", "blue"))
        self.assertFalse(save_memory("preference", "favorite_color", ""))
        self.assertFalse(save_memory("personal", "password", "secret-value"))
        self.assertFalse(
            save_memory("personal", "login", "password: secret-value")
        )
        self.assertFalse(save_memory("preference", "favorite_color", None))
        self.assertEqual(get_memories(), [])

    def test_get_memories_limits_results(self):
        for index in range(35):
            self.assertTrue(
                save_memory("interest", f"interest_{index}", f"item {index}")
            )

        self.assertEqual(len(get_memories(limit=20)), 20)
        self.assertEqual(len(get_memories(limit=100)), 35)


if __name__ == "__main__":
    unittest.main()
