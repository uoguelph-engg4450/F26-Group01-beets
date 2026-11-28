from mediafile import MediaFile

from beets.test.helper import (
    AsIsImporterMixin,
    ImportHelper,
    IOMixin,
    PluginMixin,
    PluginTestHelper,
)


class TestSelectiveWriteWithScrub(IOMixin, PluginTestHelper):
    plugin = "scrub"

    def test_write_does_not_scrub_excluded_tags(self):
        """Loading automatic scrub does not erase tags during selective write."""
        item = self.add_item_fixture(year=2000, comments="keep")
        item.write()
        item.year = 2026
        item.comments = "replace"
        item.store()
        self.run_command("write", "-e", "comments")
        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.comments == "keep"

    def test_scrub_command_still_restores_database_tags(self):
        """Explicit scrub still restores all library tags after a selective write."""
        item = self.add_item_fixture(year=2000, comments="old")
        item.write()
        item.year = 2026
        item.comments = "restored"
        item.store()
        self.run_command("write", "-F", "year")
        self.run_command("scrub")
        disk = MediaFile(item.filepath)
        assert disk.year == 2026
        assert disk.comments == "restored"


class TestScrubbedImport(AsIsImporterMixin, PluginMixin, ImportHelper):
    db_on_disk = True
    plugin = "scrub"

    def test_tags_not_scrubbed(self):
        with self.configure_plugin({"auto": False}):
            self.run_asis_importer(write=True)

        for item in self.lib.items():
            imported_file = MediaFile(item.filepath)
            assert imported_file.artist == "Tag Artist"
            assert imported_file.album == "Tag Album"

    def test_tags_restored(self):
        with self.configure_plugin({"auto": True}):
            self.run_asis_importer(write=True)

        for item in self.lib.items():
            imported_file = MediaFile(item.filepath)
            assert imported_file.artist == "Tag Artist"
            assert imported_file.album == "Tag Album"

    def test_tags_not_scrubbed_when_nowrite(self):
        """When --nowrite is passed, scrubbing should be skipped entirely."""
        with self.configure_plugin({"auto": True}):
            self.run_asis_importer(write=False)

        for item in self.lib.items():
            imported_file = MediaFile(item.filepath)
            assert imported_file.artist == "Tag Artist"
            assert imported_file.album == "Tag Album"
