"""画面：スマホ幅で横スクロールが出ないこと、絞り込みが動くこと。playwright が無い環境では飛ばす。"""
import subprocess
import sys
import time
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def url():
    p = subprocess.Popen([sys.executable, "-m", "http.server", "8799", "--bind", "127.0.0.1"], cwd=DOCS,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    yield "http://127.0.0.1:8799/"
    p.terminate()


@pytest.mark.parametrize("w", [320, 390, 768, 1280])
def test_no_horizontal_scroll(url, w):
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:  # ブラウザが無い環境
            pytest.skip(str(e))
        p = b.new_page(viewport={"width": w, "height": 800})
        p.route("**/fonts.*/**", lambda r: r.abort())
        p.goto(url)
        p.wait_for_selector(".ev")
        assert p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
        b.close()


def test_filters(url):
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:
            pytest.skip(str(e))
        p = b.new_page()
        p.route("**/fonts.*/**", lambda r: r.abort())
        p.goto(url)
        p.wait_for_selector(".ev")
        total = p.locator(".ev").count()
        p.click("#freeBox .tab")
        free = p.locator(".ev").count()
        assert 0 < free <= total
        p.click("#plats .tab:has-text('YouTube')")
        assert all("YouTube" in t for t in p.locator(".ev .badges").all_inner_texts())
        b.close()


def test_sections_switch(url):
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:
            pytest.skip(str(e))
        p = b.new_page()
        p.route("**/fonts.*/**", lambda r: r.abort())
        p.goto(url)
        p.wait_for_selector(".ev")
        assert "単独公演" not in " ".join(p.locator(".ev .st").all_inner_texts())
        p.click("#sects .tab:has-text('単独')")
        p.wait_for_timeout(100)
        sts = p.locator(".ev .st").all_inner_texts()
        assert sts and all("単独公演" in t for t in sts)
        assert any("級" in t for t in p.locator("#scales .tab").all_inner_texts())
        p.click("#sects .tab:has-text('フェス')")
        assert "単独公演" not in " ".join(p.locator(".ev .st").all_inner_texts())
        b.close()


def test_archive_tab(url):
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:
            pytest.skip(str(e))
        p = b.new_page()
        p.route("**/fonts.*/**", lambda r: r.abort())
        p.goto(url)
        p.wait_for_selector(".ev")
        p.click("#sects .tab:has-text('アーカイブ')")
        p.wait_for_timeout(100)
        sts = p.locator(".ev .st").all_inner_texts()
        assert sts and all("アーカイブ公開中" in t for t in sts)
        assert p.locator(".ev .arch").count() == len(sts)
        b.close()
