"""Regression checks for online startup failures and nonblocking tunnel output."""
import queue
from unittest.mock import Mock, patch

import pytest

from scripts import run_online


def test_tunnel_silence_has_a_real_timeout():
    process = Mock()
    process.poll.return_value = None
    with pytest.raises(RuntimeError, match="60 giay"):
        run_online.wait_for_tunnel(process, queue.Queue(), timeout=0.02)


def test_tunnel_exit_without_url_is_reported():
    lines = queue.Queue()
    lines.put("failed to request quick Tunnel: DNS lookup failed\n")
    lines.put(None)
    with pytest.raises(RuntimeError, match="Cloudflare da dung"):
        run_online.wait_for_tunnel(Mock(), lines)


def test_tunnel_url_is_extracted():
    lines = queue.Queue()
    lines.put("INF | https://example-test.trycloudflare.com |\n")
    assert run_online.wait_for_tunnel(Mock(), lines) == "https://example-test.trycloudflare.com"


def test_public_url_waits_for_dns_and_https_health():
    tunnel = Mock()
    tunnel.poll.return_value = None
    with patch.object(run_online, "public_health_ready", side_effect=[False, False, True]) as health, \
         patch.object(run_online.time, "sleep") as sleep:
        run_online.wait_for_public_url(tunnel, None, "https://example-test.trycloudflare.com", timeout=5)
    assert health.call_count == 3
    assert sleep.call_count == 2


def test_public_url_fails_if_tunnel_stops_before_becoming_ready():
    tunnel = Mock()
    tunnel.poll.return_value = 1
    with patch.object(run_online, "public_health_ready") as health:
        with pytest.raises(RuntimeError, match="Cloudflare da dung"):
            run_online.wait_for_public_url(tunnel, None, "https://example-test.trycloudflare.com")
    health.assert_not_called()


def test_new_tunnel_url_updates_only_ios_debug_setting(tmp_path):
    constants = tmp_path / "Constants.swift"
    constants.write_text(
        'let otherURL = "https://keep.example.com"\n'
        '    static let debugAPIBaseURL = "https://old.trycloudflare.com"\n',
        encoding="utf-8",
    )
    run_online.update_ios_debug_url("https://new-link.trycloudflare.com", constants)
    assert constants.read_text(encoding="utf-8") == (
        'let otherURL = "https://keep.example.com"\n'
        '    static let debugAPIBaseURL = "https://new-link.trycloudflare.com"\n'
    )


def test_invalid_tunnel_url_does_not_change_ios_source(tmp_path):
    constants = tmp_path / "Constants.swift"
    original = 'static let debugAPIBaseURL = "https://old.trycloudflare.com"\n'
    constants.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError):
        run_online.update_ios_debug_url("https://example.com/#overview", constants)
    assert constants.read_text(encoding="utf-8") == original


def test_backend_exit_fails_before_opening_a_tunnel():
    process = Mock()
    process.poll.return_value = 1
    with patch.object(run_online, "health_ready") as health:
        with pytest.raises(RuntimeError, match="Backend da dung"):
            run_online.wait_for_backend(process)
    health.assert_not_called()


def test_failed_build_does_not_continue():
    with patch.object(run_online.shutil, "which", return_value="npm.cmd"), patch.object(run_online.Path, "is_dir", return_value=True), patch.object(run_online.subprocess, "run", return_value=Mock(returncode=1)):
        with pytest.raises(RuntimeError, match="Build frontend that bai"):
            run_online.build_frontend()


def test_cleanup_kills_process_if_terminate_times_out():
    process = Mock()
    process.poll.return_value = None
    process.wait.side_effect = [run_online.subprocess.TimeoutExpired("worker", 8), 0]
    with patch.object(run_online.os, "name", "posix"):
        run_online.stop_process(process)
    process.terminate.assert_called_once()
    process.kill.assert_called_once()


def test_cleanup_leaves_exited_process_alone():
    process = Mock()
    process.poll.return_value = 0
    run_online.stop_process(process)
    process.terminate.assert_not_called()


def test_windows_cleanup_stops_the_owned_process_tree():
    process = Mock(pid=12345)
    process.poll.return_value = None
    with patch.object(run_online.os, "name", "nt"), patch.object(run_online.subprocess, "run", return_value=Mock(returncode=0)) as run:
        run_online.stop_process(process)
    assert run.call_args.args[0] == ["taskkill", "/PID", "12345", "/T", "/F"]
    process.wait.assert_called_once()
    process.terminate.assert_not_called()
