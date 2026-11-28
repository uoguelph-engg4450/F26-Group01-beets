from unittest.mock import patch

import pytest
from mediafile import MediaField, MediaFile, MP3DescStorageStyle

from beets.exceptions import UserError
from beets.library import Item, ReadError
from beets.plugins import BeetsPlugin
from beets.test.helper import BeetsTestCase, IOMixin, TestHelper


class WriteTest(IOMixin, BeetsTestCase):
    def write_cmd(self, *args):
        return self.run_with_output("write", *args)

    def test_update_mtime(self):
        item = self.add_item_fixture()
        item["title"] = "a new title"
        item.store()

        item = self.lib.items().get()
        assert item.mtime == 0

        self.write_cmd()
        item = self.lib.items().get()
        assert item.mtime == item.current_mtime()

    def test_non_metadata_field_unchanged(self):
        """Changing a non-"tag" field like `bitrate` and writing should
        have no effect.
        """
        # An item that starts out "clean".
        item = self.add_item_fixture()
        item.read()

        # ... but with a mismatched bitrate.
        item.bitrate = 123
        item.store()

        output = self.write_cmd()

        assert output == ""

    def test_write_metadata_field(self):
        item = self.add_item_fixture()
        item.read()
        old_title = item.title

        item.title = "new title"
        item.store()

        output = self.write_cmd()

        assert f"{old_title} -> new title" in output


class TestSelectiveWrite(IOMixin, TestHelper):
    @pytest.mark.parametrize(
        "option", ["-F", "--field", "-e", "--exclude-field"]
    )
    def test_missing_option_argument_is_rejected(self, option):
        """A missing value exits with usage status 2 without changing any item."""
        item = self.prepare_item()
        before = item.filepath.read_bytes()
        state = dict(self.lib.get_item(item.id))
        with pytest.raises(SystemExit) as exc:
            self.run_command("write", option)
        assert exc.value.code == 2
        assert item.filepath.read_bytes() == before
        assert dict(self.lib.get_item(item.id)) == state

    @pytest.mark.parametrize("extension", ["mp3", "flac"])
    @pytest.mark.parametrize(
        "args", [["-F", "year"], ["-e", "comments", "-e", "lyrics"]]
    )
    def test_empty_database_values_do_not_clear_unselected_tags(
        self, extension, args
    ):
        """Nonempty comments and lyrics survive even when the database is empty."""
        item = self.prepare_item(extension)
        disk = MediaFile(item.filepath)
        disk.lyrics = "hand-written lyrics"
        disk.save()
        item.comments = ""
        item.lyrics = ""
        item.store()
        self.run_command("write", *args)
        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.comments == "keep"
        assert disk.lyrics == "hand-written lyrics"
        stored = self.lib.get_item(item.id)
        assert stored.comments == ""
        assert stored.lyrics == ""

    @pytest.mark.parametrize("extension", ["mp3", "flac"])
    @pytest.mark.parametrize(
        "args,expected_fields",
        [
            (["--pretend", "--field", "year"], {"year"}),
            (
                ["--pretend", "--field", "year", "--field", "title"],
                {"year", "title"},
            ),
            (["--pretend", "--exclude-field", "comments"], {"year", "title"}),
            (
                [
                    "--pretend",
                    "--force",
                    "--field",
                    "year",
                    "--exclude-field",
                    "year",
                ],
                set(),
            ),
        ],
    )
    def test_real_preview_is_read_only(self, extension, args, expected_fields):
        """Real preview changes neither file bytes/mtime nor any library record."""
        first = self.prepare_item(extension)
        second = self.prepare_item("flac" if extension == "mp3" else "mp3")
        items = [first, second]
        contents = [item.filepath.read_bytes() for item in items]
        mtimes = [item.filepath.stat().st_mtime_ns for item in items]
        state = [dict(item) for item in self.lib.items()]
        output = self.run_with_output("write", *args)
        for field in ("year", "title", "comments"):
            assert (f"{field}:" in output) == (field in expected_fields)
        assert [item.filepath.read_bytes() for item in items] == contents
        assert [item.filepath.stat().st_mtime_ns for item in items] == mtimes
        assert [dict(item) for item in self.lib.items()] == state

    @pytest.mark.parametrize("option", ["-f", "--force"])
    @pytest.mark.parametrize(
        "selection", [["--field", "year"], ["--exclude-field", "comments"]]
    )
    def test_force_with_real_changed_values(self, option, selection):
        """Force writes the requested values but never overwrites comments."""
        item = self.prepare_item()
        self.run_command("write", option, *selection)
        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.comments == "keep"
        assert disk.title == (
            "disk title" if selection[0] == "--field" else "new title"
        )

    def test_multiple_tracks_are_written(self):
        """An unrestricted query updates the selected year on both formats."""
        items = [self.prepare_item("mp3"), self.prepare_item("flac")]
        self.run_command("write", "--field=year")
        for item in items:
            disk = MediaFile(item.filepath)
            assert disk.year == 2026
            assert disk.comments == "keep"
            assert disk.title == "disk title"

    def test_unrestricted_write_after_restricted_write(self):
        """Selections are per invocation and do not leak into a later write."""
        item = self.prepare_item()
        self.run_command("write", "-F", "year")
        assert MediaFile(item.filepath).comments == "keep"
        self.run_command("write")
        disk = MediaFile(item.filepath)
        assert (disk.year, disk.title, disk.comments) == (
            2026,
            "new title",
            "replace",
        )

    def test_plugin_field_is_valid_and_previewed(self):
        BeetsPlugin().add_media_field(
            "selective_custom",
            MediaField(MP3DescStorageStyle("selective_custom")),
        )
        try:
            item = self.prepare_item()
            item["selective_custom"] = "new value"
            item.store()
            output = self.run_with_output("write", "-F", "selective_custom")
            assert "selective_custom:" in output
            disk = MediaFile(item.filepath)
            assert disk.selective_custom == "new value"
            assert disk.title == "disk title"
        finally:
            delattr(MediaFile, "selective_custom")
            Item._media_fields.remove("selective_custom")

    def test_excluding_all_fields_does_not_force_write(self):
        self.prepare_item()
        args = [
            arg
            for field in sorted(Item._media_fields & set(MediaFile.fields()))
            for arg in ("-e", field)
        ]
        with patch.object(Item, "try_sync", autospec=True) as sync:
            self.run_command("write", "-f", *args)
        sync.assert_not_called()

    def test_write_failure_continues_to_next_item(self):
        blocked = self.prepare_item()
        remaining = self.prepare_item("flac")
        blocked.albumtypes = ["album", "live"]
        blocked.write()
        blocked.albumtype = "single"
        blocked.year = 2030
        blocked.store()
        remaining.albumtype = "album"
        remaining.albumtypes = ["album"]
        remaining.year = 2000
        remaining.write()
        remaining.year = 2026
        remaining.store()
        before = blocked.filepath.read_bytes()
        self.run_command("write", "-F", "year", "-F", "albumtype")
        assert blocked.filepath.read_bytes() == before
        assert MediaFile(remaining.filepath).year == 2026

    def prepare_item(self, extension="mp3"):
        item = self.add_item_fixture(format=extension)
        item.update({"year": 2000, "title": "disk title", "comments": "keep"})
        item.write()
        item.update({"year": 2026, "title": "new title", "comments": "replace"})
        item.store()
        return item

    @pytest.mark.parametrize("extension", ["mp3", "flac", "m4a"])
    @pytest.mark.parametrize(
        "args,year,title,comments",
        [
            (["-F", "year"], 2026, "disk title", "keep"),
            (["--field", "year", "-F", "title"], 2026, "new title", "keep"),
            (["-e", "comments"], 2026, "new title", "keep"),
            (["--exclude-field=comments"], 2026, "new title", "keep"),
            (["-e", "comments", "-e", "comments"], 2026, "new title", "keep"),
            (
                ["-e", "comments", "--exclude-field", "title"],
                2026,
                "disk title",
                "keep",
            ),
            (
                ["-F", "year", "-F", "title", "-e", "title"],
                2026,
                "disk title",
                "keep",
            ),
            (["-F", "year", "-F", "year"], 2026, "disk title", "keep"),
            ([], 2026, "new title", "replace"),
        ],
    )
    def test_write_selection(self, extension, args, year, title, comments):
        item = self.prepare_item(extension)
        self.run_command("write", *args)
        disk = MediaFile(item.filepath)
        assert (disk.year, disk.title, disk.comments) == (year, title, comments)
        stored = self.lib.get_item(item.id)
        assert stored.comments == "replace"
        assert stored.mtime == stored.current_mtime()

    @pytest.mark.parametrize("force", [[], ["-f"]])
    def test_preview_is_read_only(self, force):
        item = self.prepare_item()
        before = item.filepath.read_bytes()
        state = dict(self.lib.get_item(item.id))
        with patch.object(Item, "write", autospec=True) as write:
            output = self.run_with_output("write", "-p", "-F", "year", *force)
        assert "year:" in output
        assert "title:" not in output
        assert "comments:" not in output
        write.assert_not_called()
        assert item.filepath.read_bytes() == before
        assert dict(self.lib.get_item(item.id)) == state

    @pytest.mark.parametrize("force", [[], ["-f"]])
    def test_empty_selection_is_read_only(self, force):
        item = self.prepare_item()
        before = item.filepath.read_bytes()
        state = dict(self.lib.get_item(item.id))
        with patch.object(Item, "try_sync", autospec=True) as sync:
            self.run_command("write", "-F", "year", "-e", "year", *force)
        sync.assert_not_called()
        assert item.filepath.read_bytes() == before
        assert dict(self.lib.get_item(item.id)) == state

    @pytest.mark.parametrize(
        "args",
        [
            ["-F", "yeer"],
            ["-e", "yeer"],
            ["-F", "path"],
            ["-F", "bitrate"],
            ["-e", "added"],
            ["-F", "yeer", "-e", "yeer"],
            ["-F", "year", "-F", "yeer"],
            ["-e", "comments", "-e", "yeer"],
            ["--field", "Year"],
            ["--field", "year,title"],
        ],
    )
    def test_invalid_selection_writes_nothing(self, args):
        items = [self.prepare_item(), self.prepare_item("flac")]
        before = [item.filepath.read_bytes() for item in items]
        states = [dict(item) for item in self.lib.items()]
        with patch.object(Item, "write", autospec=True) as write:
            with pytest.raises(UserError, match="Unknown or non-writable"):
                self.run_command("write", *args)
        write.assert_not_called()
        assert [item.filepath.read_bytes() for item in items] == before
        assert [dict(item) for item in self.lib.items()] == states

    def test_unselected_changes_do_not_trigger_write(self):
        item = self.prepare_item()
        item.year = 2000
        item.store()
        with patch.object(Item, "write", autospec=True) as write:
            output = self.run_with_output("write", "-F", "year")
        assert output == ""
        write.assert_not_called()

    def test_force_writes_only_selected_equal_field(self):
        item = self.prepare_item()
        item.year = 2000
        item.store()
        with patch(
            "beets.library.models.MediaFile.save",
            autospec=True,
            side_effect=MediaFile.save,
        ) as save:
            self.run_command("write", "-f", "-F", "year")
        save.assert_called_once()
        disk = MediaFile(item.filepath)
        assert disk.comments == "keep"
        assert disk.title == "disk title"

    def test_query_limits_items(self):
        first = self.prepare_item()
        second = self.prepare_item("flac")
        self.run_command("write", "-F", "year", f"id:{first.id}")
        assert MediaFile(first.filepath).year == 2026
        assert MediaFile(second.filepath).year == 2000

    def test_no_matches(self):
        with pytest.raises(UserError, match="No matching items to write"):
            self.run_command("write", "-F", "year", "title:absent")

    def test_missing_file_does_not_stop_other_items(self):
        missing = self.prepare_item()
        remaining = self.prepare_item("flac")
        missing.filepath.unlink()
        self.run_command("write", "-F", "year")
        assert MediaFile(remaining.filepath).year == 2026

    def test_read_error_does_not_write(self):
        item = self.prepare_item()
        with (
            patch.object(
                Item, "from_path", side_effect=ReadError(item.path, "bad file")
            ),
            patch.object(Item, "write", autospec=True) as write,
        ):
            self.run_command("write", "-F", "year")
        write.assert_not_called()
