"""Regressions for transport fallback and refusing false version upgrades."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

CORE = Path(__file__).resolve().parents[1] / 'Resources/core.sh'
BASH = os.environ.get('GROWTOPIA_TEST_BASH', '/bin/bash')


class UpdateSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='gt-source-')
        self.root = Path(self.tmp.name)
        for name in ('state', 'work', 'run', 'apps'):
            (self.root / name).mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def shell(self, script, success=True):
        values = dict(STATE=self.root/'state', WORK=self.root/'work',
                      RUN_DIR=self.root/'run', TARGET=self.root/'apps/Growtopia.app')
        prelude = 'source ' + shlex.quote(str(CORE)) + '\n'
        prelude += '\n'.join(k+'='+shlex.quote(str(v)) for k,v in values.items())+'\n'
        result = subprocess.run([BASH, '-c', prelude+script], capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout+result.stderr)
        return result

    def fake_curl(self, body):
        path = self.root/'curl'
        path.write_text('#!/bin/bash\n'+body)
        path.chmod(0o755)
        return 'CURL='+shlex.quote(str(path))+'\n'

    def test_query_rejection_retries_canonical_url(self):
        mock = self.fake_curl(r'''url=${!#}
while [[ $# -gt 0 ]]; do
 if [[ "$1" = -D ]]; then headers=$2; shift; fi
 shift
done
if [[ "$url" = *gtlauncher=* ]]; then
 printf 'HTTP/1.1 403 Forbidden\r\n\r\n' > "$headers"; printf 403
else
 printf 'HTTP/1.1 200 OK\r\nContent-Length: 1234\r\n\r\n' > "$headers"; printf 200
fi
''')
        self.shell(mock+'''SOURCE=website
probe_remote
[[ "$FETCH_URL" = 'https://growtopiagame.com/Growtopia-mac.dmg' ]]
[[ "$REMOTE_LENGTH" = 1234 ]]
''')

    def test_head_rejection_uses_one_byte_get_and_total_size(self):
        mock = self.fake_curl(r'''method=GET
while [[ $# -gt 0 ]]; do
 case "$1" in --head) method=HEAD ;; -D) headers=$2; shift ;; --range) [[ "$2" = 0-0 ]] || exit 99; shift ;; esac
 shift
done
if [[ "$method" = HEAD ]]; then
 printf 'HTTP/1.1 405 Method Not Allowed\r\n\r\n' > "$headers"; printf 405
else
 printf 'HTTP/1.1 206 Partial Content\r\nContent-Length: 1\r\nContent-Range: bytes 0-0/340070658\r\nETag: "range"\r\n\r\n' > "$headers"; printf x
fi
''')
        self.shell(mock+'''probe_remote
[[ "$REMOTE_LENGTH" = 340070658 ]]
[[ "$(cat "$WORK/probe-byte")" = x ]]
[[ "$REMOTE_ETAG" = '"range"' ]]
''')

    def test_range_ignored_size_limit_still_proves_get_endpoint(self):
        mock = self.fake_curl(r'''method=GET
while [[ $# -gt 0 ]]; do
 case "$1" in --head) method=HEAD ;; -D) headers=$2; shift ;; esac
 shift
done
if [[ "$method" = HEAD ]]; then
 printf 'HTTP/1.1 403 Forbidden\r\n\r\n' > "$headers"; printf 403
else
 printf 'HTTP/1.1 200 OK\r\nContent-Length: 340070658\r\n\r\n' > "$headers"; exit 63
fi
''')
        self.shell(mock+'probe_remote; [[ "$REMOTE_LENGTH" = 340070658 ]]')

    def test_external_redirect_is_never_requested(self):
        mock = self.fake_curl(r'''url=${!#}
[[ "$url" = https://growtopiagame.com/* ]] || exit 99
while [[ $# -gt 0 ]]; do
 if [[ "$1" = -D ]]; then headers=$2; shift; fi
 shift
done
printf 'HTTP/1.1 302 Found\r\nLocation: https://evil.example/game.dmg\r\n\r\n' > "$headers"
printf 302
''')
        self.shell(mock+'SOURCE=website; if probe_remote; then exit 90; fi')

    def test_macos_curl_56_on_redirect_body_follows_official_location(self):
        # Exact sequence in the user's log: HEAD 502, GET 302 + curl 56.
        mock = self.fake_curl(r'''url=${!#}; method=GET
while [[ $# -gt 0 ]]; do
 case "$1" in --head) method=HEAD ;; -D) headers=$2; shift ;; esac
 shift
done
if [[ "$method" = HEAD ]]; then
 printf 'HTTP/1.1 502 Bad Gateway\r\n\r\n' > "$headers"; printf 502
elif [[ "$url" = https://growtopiagame.com/* ]]; then
 printf 'HTTP/1.1 302 Found\r\nLocation: https://ubistatic-a.akamaihd.net/0098/test-current/Growtopia.dmg\r\nContent-Length: 200\r\n\r\n' > "$headers"
 printf 'curl: (56) Maximum file size exceeded\n' >&2; exit 56
elif [[ "$url" = https://ubistatic-a.akamaihd.net/0098/test-current/Growtopia.dmg ]]; then
 printf 'HTTP/1.1 206 Partial Content\r\nContent-Length: 1\r\nContent-Range: bytes 0-0/350000000\r\n\r\n' > "$headers"; printf x
else exit 99
fi
''')
        result = self.shell(mock+'''SOURCE=website
probe_remote
[[ "$FETCH_URL" = 'https://ubistatic-a.akamaihd.net/0098/test-current/Growtopia.dmg' ]]
[[ "$REMOTE_LENGTH" = 350000000 ]]
''')
        self.assertIn('Following official redirect:', result.stdout)

    def test_final_200_size_limit_curl_56_is_distinguished_from_receive_failure(self):
        mock = self.fake_curl(r'''while [[ $# -gt 0 ]]; do
 if [[ "$1" = -D ]]; then headers=$2; shift; fi
 shift
done
printf 'HTTP/1.1 200 OK\r\nContent-Length: 340070658\r\n\r\n' > "$headers"
printf '%s\n' "$GT_ERROR" >&2; exit 56
''')
        self.shell(mock+'''FETCH_URL=https://growtopiagame.com/Growtopia-mac.dmg
export GT_ERROR='curl: (56) Maximum file size exceeded'
probe_url GET
export GT_ERROR='curl: (56) Recv failure: Connection reset by peer'
if probe_url GET; then exit 90; fi
''')

    def test_redirect_size_limit_cannot_escape_host_allowlist(self):
        mock = self.fake_curl(r'''while [[ $# -gt 0 ]]; do
 if [[ "$1" = -D ]]; then headers=$2; shift; fi
 shift
done
printf 'HTTP/1.1 302 Found\r\nLocation: https://evil.example/game.dmg\r\n\r\n' > "$headers"
printf 'curl: (56) Maximum file size exceeded\n' >&2; exit 56
''')
        result = self.shell(mock+'''FETCH_URL=https://growtopiagame.com/Growtopia-mac.dmg
if probe_url GET; then exit 90; fi
''')
        self.assertIn('Blocked redirect outside official HTTPS hosts', result.stdout)

    def test_failed_request_cannot_reuse_previous_redirect_headers(self):
        mock = self.fake_curl('exit 7\n')
        (self.root/'work/headers').write_text('HTTP/1.1 302 Found\r\nLocation: https://growtopiagame.com/old\r\n\r\n')
        result = self.shell(mock+'''FETCH_URL=https://growtopiagame.com/Growtopia-mac.dmg
if probe_url GET; then exit 90; fi
''')
        self.assertNotIn('Following official redirect', result.stdout)

    def test_redirect_loop_is_bounded_even_when_bodies_exceed_limit(self):
        mock = self.fake_curl(r'''while [[ $# -gt 0 ]]; do
 if [[ "$1" = -D ]]; then headers=$2; shift; fi
 shift
done
printf 'HTTP/1.1 302 Found\r\nLocation: /loop\r\n\r\n' > "$headers"
exit 56
''')
        result = self.shell(mock+'''FETCH_URL=https://growtopiagame.com/Growtopia-mac.dmg
if probe_url GET; then exit 90; fi
''')
        self.assertEqual(result.stdout.count('Following official redirect'), 5)

    def test_inspection_falls_back_without_changing_saved_preference(self):
        self.shell('''SOURCE=website; PREFERRED_SOURCE=website
write_setting source website
probe_remote() { [[ "$SOURCE" = cdn ]]; }
cache_matches() { return 1; }
write_info() { :; }
inspect_remote
[[ "$SOURCE" = cdn && "$PREFERRED_SOURCE" = website ]]
[[ "$(read_setting source)" = website ]]
[[ "$DOWNLOAD_STATE" = changed ]]
''')

    def flow(self, versions, mode='update', extra=''):
        target=self.root/'apps/Growtopia.app'
        target.mkdir()
        (target/'version').write_text('5.61')
        for source,version in versions.items():
            (self.root/'state'/source).write_text(version)
        return self.shell('''
MODE='''+shlex.quote(mode)+'''
PREFERRED_SOURCE=cdn
plist_value() { cat "$1/version"; }
ensure_not_running() { :; }
write_info() { :; }
cache_matches() { return 1; }
probe_remote() { printf 'probe:%s\n' "$SOURCE" >> "$STATE/calls"; [[ -s "$STATE/$SOURCE" ]]; }
download_dmg() { printf 'download:%s\n' "$SOURCE" >> "$STATE/calls"; }
stage_download() {
 STAGE=$(mktemp -d "${TARGET%/*}/.stage.XXXXXX")
 mkdir "$STAGE/Growtopia.app"
 NEW_VERSION=$(cat "$STATE/$SOURCE")
 printf '%s' "$NEW_VERSION" > "$STAGE/Growtopia.app/version"
}
apply_trust() { :; }
remember_download() { DOWNLOAD_STATE=downloaded; }
finish_update() { printf installed >> "$STATE/calls"; }
dialog() { printf dialog >> "$STATE/calls"; return 1; }
launch_game() { printf launched >> "$STATE/calls"; }
'''+extra+'''
update_and_play
printf '%s' "$DOWNLOAD_STATE" > "$STATE/outcome"
''')

    def test_same_version_tries_second_source_and_installs_newer(self):
        self.flow(dict(cdn='5.61', website='5.62'))
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.62')
        self.assertEqual((self.root/'apps/.Growtopia.previous.app/version').read_text(), '5.61')
        self.assertEqual((self.root/'state/outcome').read_text(), 'downloaded')

    def test_two_old_sources_keep_game_without_false_success_or_launch(self):
        self.flow(dict(cdn='5.61', website='5.60'))
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.61')
        self.assertFalse((self.root/'apps/.Growtopia.previous.app').exists())
        self.assertEqual((self.root/'state/outcome').read_text(), 'no-newer')
        self.assertNotIn('installed', (self.root/'state/calls').read_text())
        self.assertNotIn('launched', (self.root/'state/calls').read_text())

    def test_play_requires_explicit_consent_to_launch_old_game(self):
        self.flow(dict(cdn='5.61', website='5.61'), mode='play')
        calls=(self.root/'state/calls').read_text()
        self.assertIn('dialog', calls)
        self.assertNotIn('launched', calls)

    def test_explicit_fresh_download_can_reinstall_same_version(self):
        self.flow(dict(cdn='5.61'), mode='fresh')
        self.assertEqual((self.root/'state/outcome').read_text(), 'downloaded')
        self.assertTrue((self.root/'apps/.Growtopia.previous.app').exists())

    def test_fresh_download_does_not_downgrade(self):
        self.flow(dict(cdn='5.60', website='5.59'), mode='fresh')
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.61')
        self.assertEqual((self.root/'state/outcome').read_text(), 'no-newer')

    def test_unavailable_source_falls_back_to_newer_download(self):
        self.flow(dict(website='5.62'))
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.62')

    def test_failed_download_falls_back_without_installing_partial_file(self):
        self.flow(dict(cdn='5.62', website='5.62'), extra='''
download_dmg() { [[ "$SOURCE" = website ]]; }
''')
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.62')

    def test_cached_source_does_not_hide_a_newer_other_source(self):
        self.flow(dict(cdn='5.61', website='5.62'), extra='''
cache_matches() { [[ "$SOURCE" = cdn ]]; }
''')
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.62')
        self.assertNotIn('download:cdn', (self.root/'state/calls').read_text())

    def test_unknown_download_version_does_not_replace_installed_game(self):
        self.flow(dict(cdn='unknown', website='unknown'))
        self.assertEqual((self.root/'apps/Growtopia.app/version').read_text(), '5.61')
        self.assertEqual((self.root/'state/outcome').read_text(), 'no-newer')


if __name__ == '__main__':
    unittest.main()
