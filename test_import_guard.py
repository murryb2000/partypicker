import unittest
from unittest.mock import patch
from party_picker import CheckFiles
import test_party_picker as fixture
from core import read_playlist, network_roots


class ImportGuard(unittest.TestCase):
    setUp = fixture.PartyPickerTests.setUp
    tearDown = fixture.PartyPickerTests.tearDown

    def test_local_and_mapped_drives(self):
        with patch('core.local_volume', side_effect=lambda d: d == 'C:'):
            self.assertEqual(network_roots([r'C:\song.mp3', r'Z:\one.flac', r'Z:\two.flac']), ['Z:'])

    def test_both_unc_spellings(self):
        self.assertEqual(network_roots([r'\\nas\music\a.flac', '//nas/music/b.mp3']),
                         [r'\\nas\music'])

    def test_reject_device_and_ambiguous_names(self):
        p = self.root/'bad.m3u8'
        for value in [r'\\?\UNC\nas\music\a.mp3', r'\\.\pipe\test', 'Z:track.mp3',
                      'file://nas/a', 'song.mp3:stream', 'bad\0track']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.write_text(value, encoding='utf-8')
                read_playlist(p)

    def test_cancel_before_refresh_or_probe(self):
        p = self.root/'incoming.m3u8'
        p.write_text('#EXTM3U\nlocal.mp3\n//nas/music/song.flac\n', encoding='utf-8')
        self.w.selected = [self.a]
        old = self.w.playlist
        done = []
        with patch.object(self.w, 'confirm_network', return_value=False) as ask, \
                patch.object(self.w, 'check_files') as check, patch.object(self.w, 'refresh') as refresh:
            self.w.load_playlist(p, on_success=lambda: done.append(1))
            fixture.wait_for(lambda: not self.w.loading_playlist)
            ask.assert_called_once()
            check.assert_not_called()
            refresh.assert_not_called()
        self.assertEqual((self.w.selected, self.w.playlist, done), ([self.a], old, []))

    def test_approval_preserves_exact_list(self):
        p = self.root/'songs.m3u'
        p.write_text(self.a.name, encoding='utf-8')
        events = []
        with patch('party_picker.network_roots', return_value=['Z:']), \
                patch.object(self.w, 'confirm_network', side_effect=lambda roots: events.append('ask') or True), \
                patch.object(self.w, 'check_files', side_effect=lambda entries: events.append('check')):
            self.w.load_playlist(p)
            fixture.wait_for(lambda: not self.w.loading_playlist)
        self.assertEqual(events, ['ask', 'check'])
        self.assertEqual(self.w.selected, [self.a])

    def test_allowed_share_online_and_offline(self):
        p = self.root/'share.m3u8'
        p.write_text('//nas/music/song.flac', encoding='utf-8')
        for available in (True, False):
            events = []
            def simulate(job):
                events.append('check')
                job.publish('result', job.entries, [available])
            with patch.object(self.w, 'confirm_network', side_effect=lambda roots: events.append('allow') or True), \
                    patch.object(self.w, 'request_durations'), patch.object(CheckFiles, 'run', simulate):
                self.w.load_playlist(p)
                fixture.wait_for(lambda: not self.w.loading_playlist and not self.w.jobs)
                fixture.APP.processEvents()
                self.assertEqual(events, ['allow', 'check'])
                self.assertEqual(self.w.picks.item(0).text().startswith('⚠'), not available)

    def test_delayed_probe_after_return(self):
        token = self.w.play_token
        self.w.pending_seek = 5000
        self.w.preview_timer.start()
        self.w.show_manager()
        self.assertIsNone(self.w.pending_seek)
        self.assertFalse(self.w.preview_timer.isActive())
        self.w.show_picker()
        self.w.probed(token, self.a, None, '')
        self.assertTrue(self.w.player.source().isEmpty())

    def test_inactive_picker_cannot_launch(self):
        self.w.show_manager()
        with patch.object(self.w, 'launch') as launch:
            self.w.play_path(self.a)
            launch.assert_not_called()
