"""White-box tests for Item.write(), Item.try_write() and Item.try_sync().

Tests are named after the basis paths in step5-whitebox-testing.md
(W = write, TW = try_write, TS = try_sync).
"""

from __future__ import annotations

import shutil
from unittest.mock import patch

import pytest
from mediafile import MediaFile, UnreadableFileError

import beets.library
from beets import config
from beets.library.exceptions import ReadError, WriteError
from beets.test.helper import TestHelper

SEND = "beets.library.models.plugins.send"


def events(send_mock) -> list[str]:
    return [call.args[0] for call in send_mock.call_args_list]


class TestItemWriteWhiteBox(TestHelper):
    def _written(self, **values):
        # real mp3 whose tags already match the db
        values.setdefault("year", 2000)
        values.setdefault("title", "keep")
        item = self.add_item_fixture(**values)
        item.write()
        return item

    def test_w1_restricted_write_saves_only_selected_field(self):
        item = self._written()
        item.year = 2026
        item.title = "replace"
        item.mtime = 0

        with patch(SEND, wraps=beets.plugins.send) as send:
            item.write(fields=["year"])

        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.title == "keep"
        assert item.mtime == item.current_mtime()
        assert events(send) == ["write", "after_write"]

    def test_w2_unrestricted_write_saves_all_fields(self):
        item = self._written()
        item.year = 2026
        item.title = "replace"

        item.write()

        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.title == "replace"

    def test_w3_empty_selection_is_a_no_op(self):
        item = self._written()
        item.year = 2026
        before = item.filepath.read_bytes()
        mtime = item.mtime

        with (
            patch(SEND) as send,
            patch("beets.library.models.MediaFile", wraps=MediaFile) as media,
        ):
            item.write(fields=[])

        send.assert_not_called()
        media.assert_not_called()
        assert item.filepath.read_bytes() == before
        assert item.mtime == mtime

    def test_w3b_empty_generator_selection_is_a_no_op(self):
        item = self._written()
        with patch(SEND) as send:
            item.write(fields=(f for f in ()))
        send.assert_not_called()

    def test_w4_restricted_write_to_custom_path_keeps_mtime(self):
        item = self._written()
        custom = self.temp_path / "copy.mp3"
        shutil.copy(item.filepath, custom)
        item.year = 2026
        item.title = "replace"
        item.mtime = 0

        item.write(bytes(custom), fields=["year"])

        assert MediaFile(custom).year == 2026
        assert MediaFile(custom).title == "keep"
        assert MediaFile(item.filepath).year == 2000
        assert item.mtime == 0

    def test_w5_explicit_id3v23_is_passed_to_mediafile(self):
        item = self._written()
        config["id3v23"] = False
        item.year = 2026

        with patch("beets.library.models.MediaFile", wraps=MediaFile) as media:
            item.write(fields=["year"], id3v23=True)

        assert media.call_args.kwargs["id3v23"] is True
        assert MediaFile(item.filepath).year == 2026

    def test_w5b_default_id3v23_comes_from_config(self):
        item = self._written()
        config["id3v23"] = True
        with patch("beets.library.models.MediaFile", wraps=MediaFile) as media:
            item.write(fields=["year"])
        assert media.call_args.kwargs["id3v23"] is True

    def test_w6_extra_tags_are_filtered_by_selection(self):
        item = self._written()

        item.write(tags={"title": "replace", "year": 2026}, fields=["year"])

        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.title == "keep"
        assert item.year == 2000

    def test_w6b_extra_tags_unrestricted(self):
        item = self._written()
        item.write(tags={"title": "replace", "year": 2026})
        disk = MediaFile(item.filepath)
        assert (disk.year, disk.title) == (2026, "replace")

    def test_w7_plugin_changes_cannot_expand_selection(self):
        item = self._written()

        def listener(event, **kwargs):
            if event == "write":
                assert "title" in kwargs["tags"]
                kwargs["tags"].update(title="plugin", year=1999)

        with patch(SEND, side_effect=listener):
            item.write(fields=["year"])

        disk = MediaFile(item.filepath)
        assert disk.year == 1999
        assert disk.title == "keep"  # not selected, so dropped

    def test_w7b_plugin_changes_unrestricted(self):
        item = self._written()

        def listener(event, **kwargs):
            if event == "write":
                kwargs["tags"]["title"] = "plugin"

        with patch(SEND, side_effect=listener):
            item.write()

        assert MediaFile(item.filepath).title == "plugin"

    def test_w8_plugin_removing_selected_tags_skips_file(self):
        item = self._written()

        def listener(event, **kwargs):
            if event == "write":
                kwargs["tags"].pop("year")

        with (
            patch(SEND, side_effect=listener) as send,
            patch("beets.library.models.MediaFile", wraps=MediaFile) as media,
        ):
            item.write(fields=["year"])

        media.assert_not_called()
        assert events(send) == ["write"]

    def test_w9_restricted_read_error(self):
        item = self.create_item(year=2000)
        item.path = b"/path/does/not/exist.mp3"
        with pytest.raises(ReadError):
            item.write(fields=["year"])

    def test_w9b_unrestricted_read_error(self):
        item = self.create_item()
        item.path = b"/path/does/not/exist.mp3"
        with pytest.raises(ReadError):
            item.write()

    def test_w10_shared_storage_conflict_refuses_write(self):
        item = self.add_item_fixture(albumtypes=["album", "live"])
        item.write()
        before = item.filepath.read_bytes()
        item.albumtype = "single"

        with (
            patch(SEND, wraps=beets.plugins.send) as send,
            patch.object(MediaFile, "save") as save,
            pytest.raises(WriteError, match="albumtypes"),
        ):
            item.write(fields=["albumtype"])

        save.assert_not_called()
        assert "after_write" not in events(send)
        assert item.filepath.read_bytes() == before

    def test_w10b_selecting_all_aliases_allows_write(self):
        item = self.add_item_fixture(albumtypes=["album", "live"])
        item.write()
        item.albumtype = "single"
        item.albumtypes = ["single", "live"]

        item.write(fields=["albumtype", "albumtypes"])

        assert MediaFile(item.filepath).albumtypes == ["single", "live"]

    def test_w10c_conflict_lists_changed_fields(self):
        item = self.add_item_fixture(year=2000, month=4, day=5)
        item.write()
        item.month = 0  # also clears day in the file

        with pytest.raises(WriteError, match="day"):
            item.write(fields=["month"])

    def test_w11_restricted_save_error(self):
        item = self._written()
        item.year = 2026
        with (
            patch.object(
                MediaFile, "save", side_effect=UnreadableFileError("x", "y")
            ),
            patch(SEND, wraps=beets.plugins.send) as send,
            pytest.raises(WriteError),
        ):
            item.write(fields=["year"])
        assert "after_write" not in events(send)

    def test_w11b_unrestricted_save_error(self):
        item = self._written()
        with (
            patch.object(
                MediaFile, "save", side_effect=UnreadableFileError("x", "y")
            ),
            pytest.raises(WriteError),
        ):
            item.write()

    @pytest.mark.parametrize(
        "bad", [["bitrate"], ["nonexistent"], ["year", "path"]]
    )
    def test_w12_invalid_selection_raises_before_side_effects(self, bad):
        item = self._written()
        with (
            patch(SEND) as send,
            patch("beets.library.models.MediaFile", wraps=MediaFile) as media,
            pytest.raises(ValueError, match="non-writable"),
        ):
            item.write(fields=bad)
        send.assert_not_called()
        media.assert_not_called()


class TestItemTryWriteWhiteBox(TestHelper):
    def test_tw1_unrestricted_success_returns_true(self):
        item = self.add_item_fixture()
        with patch.object(type(item), "write") as write:
            assert item.try_write() is True
        write.assert_called_once_with(path=None, tags=None, id3v23=None)

    def test_tw2_restricted_success_forwards_fields(self):
        item = self.add_item_fixture()
        with patch.object(type(item), "write") as write:
            assert item.try_write(b"/x.mp3", {"a": 1}, True, fields=["year"])
        write.assert_called_once_with(
            path=b"/x.mp3", tags={"a": 1}, id3v23=True, fields=["year"]
        )

    def test_tw3_read_error_is_caught_and_logged(self, caplog):
        item = self.create_item()
        item.path = b"/path/does/not/exist.mp3"
        with caplog.at_level("ERROR"):
            assert item.try_write(fields=["year"]) is False
        assert "error reading" in caplog.text

    def test_tw4_write_error_is_caught_and_logged(self, caplog):
        item = self.add_item_fixture()
        with (
            patch.object(
                MediaFile, "save", side_effect=UnreadableFileError("x", "y")
            ),
            caplog.at_level("ERROR"),
        ):
            assert item.try_write() is False
        assert "error writing" in caplog.text

    def test_tw5_shared_storage_conflict_returns_false(self):
        item = self.add_item_fixture(albumtypes=["album", "live"])
        item.write()
        item.albumtype = "single"
        assert item.try_write(fields=["albumtype"]) is False

    def test_tw6_invalid_selection_is_not_swallowed(self):
        item = self.add_item_fixture()
        with pytest.raises(ValueError, match="bitrate"):
            item.try_write(fields=["bitrate"])

    def test_tw7_real_restricted_write(self):
        item = self.add_item_fixture(title="keep", year=2000)
        item.write()
        item.year, item.title = 2026, "replace"
        assert item.try_write(fields=["year"]) is True
        disk = MediaFile(item.filepath)
        assert (disk.year, disk.title) == (2026, "keep")


class TestItemTrySyncWhiteBox(TestHelper):
    def test_ts1_no_write_no_move_only_stores(self):
        item = self.add_item_fixture()
        with (
            patch.object(type(item), "try_write") as try_write,
            patch.object(type(item), "move") as move,
            patch.object(type(item), "store") as store,
        ):
            item.try_sync(False, False, fields=["year"])
        try_write.assert_not_called()
        move.assert_not_called()
        store.assert_called_once_with()

    def test_ts2_write_without_fields(self):
        item = self.add_item_fixture()
        with (
            patch.object(type(item), "try_write") as try_write,
            patch.object(type(item), "store"),
        ):
            item.try_sync(True, False)
        try_write.assert_called_once_with()

    def test_ts3_write_forwards_fields(self):
        item = self.add_item_fixture()
        selection = frozenset({"year"})
        with (
            patch.object(type(item), "try_write") as try_write,
            patch.object(type(item), "store"),
        ):
            item.try_sync(True, False, fields=selection)
        try_write.assert_called_once_with(fields=selection)

    @pytest.mark.parametrize("with_album", [True, False])
    def test_ts4_move_inside_library(self, with_album):
        item = self.add_item_fixture()
        with (
            patch.object(type(item), "move") as move,
            patch.object(type(item), "store"),
        ):
            item.try_sync(False, True, with_album, fields=["year"])
        move.assert_called_once_with(with_album=with_album)

    def test_ts5_no_move_outside_library(self):
        item = self.add_item_fixture()
        outside = self.temp_path / "outside" / "song.mp3"
        outside.parent.mkdir()
        shutil.copy(item.filepath, outside)
        item.path = bytes(outside)
        with (
            patch.object(type(item), "move") as move,
            patch.object(type(item), "store"),
        ):
            item.try_sync(False, True)
        move.assert_not_called()

    def test_ts6_no_move_without_database(self):
        item = self.create_item()
        item._db = None
        with (
            patch("beets.library.models.util.ancestry") as ancestry,
            patch.object(type(item), "move") as move,
            patch.object(type(item), "store") as store,
        ):
            item.try_sync(False, True)
        ancestry.assert_not_called()
        move.assert_not_called()
        store.assert_called_once_with()

    def test_ts7_fields_restrict_file_not_database(self):
        item = self.add_item_fixture(title="keep", year=2000)
        item.write()
        item.year, item.title = 2026, "db only"

        item.try_sync(True, False, fields=["year"])

        disk = MediaFile(item.filepath)
        assert (disk.year, disk.title) == (2026, "keep")
        stored = self.lib.get_item(item.id)
        assert (stored.year, stored.title) == (2026, "db only")
        assert stored.mtime == item.current_mtime()

    def test_ts8_write_move_and_store(self):
        item = self.add_item_fixture(title="keep", year=2000)
        item.write()
        item.year = 2026
        with (
            patch.object(type(item), "move") as move,
            patch.object(type(item), "store") as store,
        ):
            item.try_sync(True, True, fields=["year"])
        assert MediaFile(item.filepath).year == 2026
        move.assert_called_once_with(with_album=True)
        store.assert_called_once_with()