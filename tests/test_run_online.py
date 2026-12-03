"""Regression checks for online startup failures and nonblocking tunnel output."""
import queue
import socket
from unittest.mock import Mock, patch

import pytest

from scripts import run_online


def test_ngrok_returns_only_started_https_endpoint():
    lines = queue.Queue()
    lines.put('{"msg":"help", "url":"https://dashboard.ngrok.com"}\n')
    lines.put('{"msg":"started tunnel", "url":"https://demo.ngrok-free.app"}\n')
    assert run_online.wait_for_ngrok(Mock(), lines) == 'https://demo.ngrok-free.app'


def test_ngrok_auth_failure_explains_setup_without_opening_dashboard_as_endpoint():
    lines = queue.Queue()
    lines.put('not json\n')
    lines.put('{"msg":"authentication failed", "url":"https://dashboard.ngrok.com"}\n')
    lines.put(None)
    with pytest.raises(RuntimeError, match='NGROK_AUTHTOKEN'):
        run_online.wait_for_ngrok(Mock(), lines)


def test_ngrok_startup_uses_account_domain_and_ignores_cloudflare_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(run_online, 'ROOT', tmp_path)
    monkeypatch.setenv('NGROK_DOMAIN', 'demo.ngrok-free.app')
    (tmp_path / 'ngrok.exe').write_text('placeholder')
    backend, tunnel = Mock(), Mock()
    backend.poll.return_value = tunnel.poll.return_value = None
    with patch.object(run_online, 'load_dotenv'), patch.object(run_online, 'build_frontend'), \
         patch.object(run_online, 'choose_backend_port', return_value=8123), \
         patch.object(run_online, 'wait_for_backend'), \
         patch.object(run_online, 'wait_for_ngrok', return_value='https://demo.ngrok-free.app'), \
         patch.object(run_online, 'cooldown_remaining') as cooldown, \
         patch.object(run_online.subprocess, 'Popen', side_effect=[backend, tunnel]) as spawn, \
         patch.object(run_online.threading, 'Thread'), \
         patch.object(run_online, 'stop_process') as stop, \
         patch.object(run_online.webbrowser, 'open') as browser, \
         patch.object(run_online.time, 'sleep', side_effect=KeyboardInterrupt):
        assert run_online.main(['--provider', 'ngrok']) == 0
        command = spawn.call_args.args[0]
        assert command[1:3] == ['http', 'http://127.0.0.1:8123']
        assert command[-2:] == ['--url', 'https://demo.ngrok-free.app']
        cooldown.assert_not_called()
        browser.assert_called_once_with('https://demo.ngrok-free.app')
        stop.assert_any_call(backend)
        stop.assert_any_call(tunnel)


def test_online_uses_an_available_port_when_another_backend_is_running():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(('127.0.0.1', 0))
        taken = occupied.getsockname()[1]
        assert run_online.choose_backend_port() != taken


def test_online_falls_back_instead_of_reusing_an_old_backend():
    listener = Mock()
    listener.bind.side_effect = [OSError('port busy'), None]
    listener.getsockname.return_value = ('127.0.0.1', 8123)
    with patch.object(run_online.socket, 'socket') as factory:
        factory.return_value.__enter__.return_value = listener
        assert run_online.choose_backend_port() == 8123
    assert listener.bind.call_args_list[1].args == (('127.0.0.1', 0),)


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


def test_provisioning_429_is_reported_as_rate_limit_immediately():
    lines = queue.Queue()
    lines.put('quick tunnel provisioning failed with status 429: [10000] Tunnelstore request failed\n')
    lines.put(None)
    with pytest.raises(run_online.TunnelRateLimited, match='HTTP 429'):
        run_online.wait_for_tunnel(Mock(), lines)


@pytest.mark.parametrize('status', [500, 502, 503, 504])
def test_provisioning_server_error_is_retryable(status):
    lines = queue.Queue()
    lines.put(f'quick tunnel provisioning failed with status {status}: [10000] Tunnelstore request failed\n')
    lines.put(None)
    with pytest.raises(run_online.TunnelProvisioningUnavailable, match=f'HTTP {status}'):
        run_online.wait_for_tunnel(Mock(), lines)


def test_provisioning_auth_error_is_not_retryable():
    lines = queue.Queue()
    lines.put('quick tunnel provisioning failed with status 403: Forbidden\n')
    lines.put(None)
    with pytest.raises(RuntimeError) as error:
        run_online.wait_for_tunnel(Mock(), lines)
    assert not isinstance(error.value, run_online.TunnelProvisioningUnavailable)


def test_rate_limit_cooldown_expires_without_restarting_the_clock(tmp_path):
    path = tmp_path / 'cooldown.json'
    assert run_online.cooldown_remaining(path, now=100) == 0
    run_online.record_rate_limit(path, now=100)
    assert run_online.cooldown_remaining(path, now=150) == 251
    assert run_online.cooldown_remaining(path, now=401) == 0


def test_corrupt_cooldown_does_not_break_startup(tmp_path):
    path = tmp_path / 'cooldown.json'
    path.write_text('invalid', encoding='utf-8')
    assert run_online.cooldown_remaining(path, now=100) == 0


@pytest.mark.parametrize('already_limited', [False, True])
def test_rate_limit_waits_for_cloudflare_without_opening_localhost(tmp_path, monkeypatch, capsys, already_limited):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_online, 'ROOT', tmp_path)
    monkeypatch.setattr(run_online, 'COOLDOWN_FILE', tmp_path / 'cooldown.json')
    (tmp_path / 'cloudflared.exe').write_text('test placeholder', encoding='utf-8')
    if already_limited:
        run_online.record_rate_limit()
    backend, tunnel = Mock(), Mock()
    backend.poll.return_value = None
    with patch.object(run_online, 'build_frontend'), patch.object(run_online, 'load_dotenv'), \
         patch.object(run_online, 'choose_backend_port', return_value=8123), \
         patch.object(run_online, 'wait_for_backend'), \
         patch.object(run_online, 'wait_for_tunnel', side_effect=run_online.TunnelRateLimited('HTTP 429')), \
         patch.object(run_online.subprocess, 'Popen', side_effect=[backend, tunnel]) as spawn, \
         patch.object(run_online.threading, 'Thread'), \
         patch.object(run_online, 'stop_process') as stop, \
         patch.object(run_online.webbrowser, 'open') as browser, \
         patch.object(run_online.time, 'sleep', side_effect=KeyboardInterrupt) as keep_running:
        assert run_online.main([]) == 0
        keep_running.assert_called_once()
        assert spawn.call_count == (1 if already_limited else 2)
        browser.assert_not_called()
        stop.assert_any_call(backend)
    output = capsys.readouterr().out
    assert '[CHO CLOUDFLARE]' in output
    assert 'Link website LOCAL' not in output
    assert run_online.cooldown_remaining() > 0


def test_backend_exit_fails_before_opening_a_tunnel():
    process = Mock()
    process.poll.return_value = 1
    with patch.object(run_online, "health_ready") as health:
        with pytest.raises(RuntimeError, match="Backend da dung"):
            run_online.wait_for_backend(process)
    health.assert_not_called()


@pytest.mark.parametrize('error', [
    run_online.TunnelRateLimited('HTTP 429'),
    run_online.TunnelProvisioningUnavailable('HTTP 503'),
])
def test_rate_limit_retries_and_opens_only_the_cloudflare_url(tmp_path, monkeypatch, capsys, error):
    monkeypatch.setattr(run_online, 'ROOT', tmp_path)
    monkeypatch.setattr(run_online, 'COOLDOWN_FILE', tmp_path / 'cooldown.json')
    (tmp_path / 'cloudflared.exe').write_text('test placeholder', encoding='utf-8')
    backend, rejected_tunnel, working_tunnel = Mock(), Mock(), Mock()
    backend.poll.return_value = working_tunnel.poll.return_value = None
    url = 'https://retry-success.trycloudflare.com'
    with patch.object(run_online, 'build_frontend'), patch.object(run_online, 'load_dotenv'), \
         patch.object(run_online, 'choose_backend_port', return_value=8123), \
         patch.object(run_online, 'wait_for_backend'), \
         patch.object(run_online, 'cooldown_remaining', return_value=0), \
         patch.object(run_online, 'wait_for_tunnel', side_effect=[error, url]), \
         patch.object(run_online.subprocess, 'Popen', side_effect=[backend, rejected_tunnel, working_tunnel]) as spawn, \
         patch.object(run_online.threading, 'Thread'), \
         patch.object(run_online, 'stop_process') as stop, \
         patch.object(run_online.webbrowser, 'open') as browser, \
         patch.object(run_online.time, 'sleep', side_effect=KeyboardInterrupt):
        assert run_online.main([]) == 0
        assert spawn.call_count == 3
        stop.assert_any_call(rejected_tunnel)
        stop.assert_any_call(working_tunnel)
        stop.assert_any_call(backend)
        browser.assert_called_once_with(url)
    assert f'Link website online: {url}' in capsys.readouterr().out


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


def test_backend_unexpected_exit_auto_restarts_keeping_tunnel_alive(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_online, "ROOT", tmp_path)
    monkeypatch.setattr(run_online, "COOLDOWN_FILE", tmp_path / "cooldown.json")
    (tmp_path / "cloudflared.exe").write_text("test placeholder", encoding="utf-8")

    first_backend = Mock(returncode=1)
    first_backend.poll.return_value = 1
    second_backend = Mock(returncode=None)
    second_backend.poll.return_value = None
    tunnel = Mock()
    tunnel.poll.return_value = None

    with patch.object(run_online, "build_frontend"), patch.object(run_online, "load_dotenv"), \
         patch.object(run_online, "choose_backend_port", return_value=8123), \
         patch.object(run_online, "wait_for_backend"), \
         patch.object(run_online, "wait_for_tunnel", return_value="https://keep-alive.trycloudflare.com"), \
         patch.object(run_online.subprocess, "Popen", side_effect=[first_backend, tunnel, second_backend]) as spawn, \
         patch.object(run_online.threading, "Thread"), \
         patch.object(run_online, "stop_process") as stop, \
         patch.object(run_online.time, "sleep", side_effect=KeyboardInterrupt):
        assert run_online.main(["--no-browser"]) == 0
        assert spawn.call_count == 3
        stop.assert_any_call(second_backend)
        stop.assert_any_call(tunnel)
    out = capsys.readouterr().out
    assert "GIU NGUYEN link online" in out
    assert "[OK] Backend da phuc hoi thanh cong!" in out
