"""A tab loaded before a deploy loads its next page in full: every
response carries the build's stamp, and every page writes the stamp it
came from into its <head> (utils/build.py, js/build-check.js)."""

import os

import pytest
from django.urls import reverse

from utils.build import BUILD, HEADER, _stamp

pytestmark = pytest.mark.django_db


def test_every_response_carries_the_build(client):
    response = client.get(reverse("login"))

    assert response[HEADER] == BUILD


def test_a_page_writes_the_build_it_came_from(admin_client):
    body = admin_client.get(reverse("tasks:index"), follow=True).content.decode()

    assert f'<meta name="kosmos-build" content="{BUILD}" />' in body
    assert "js/build-check.js" in body


def test_the_stamp_is_the_newest_file_and_moves_when_one_changes(tmp_path):
    css = tmp_path / "static" / "a.css"
    html = tmp_path / "templates" / "b.html"
    for path in (css, html):
        path.parent.mkdir(parents=True)
        path.write_text("x")
    os.utime(css, ns=(1_000, 1_000))
    os.utime(html, ns=(2_000, 2_000))
    roots = [tmp_path / "static", tmp_path / "templates"]

    first = _stamp(roots)
    assert first == format(2_000, "x")
    # The same files read again (another worker) give the same stamp
    assert _stamp(roots) == first

    os.utime(css, ns=(3_000, 3_000))
    assert _stamp(roots) != first


def test_other_files_and_missing_folders_do_not_count(tmp_path):
    (tmp_path / "static").mkdir()
    image = tmp_path / "static" / "a.png"
    image.write_text("x")
    os.utime(image, ns=(9_000, 9_000))

    assert _stamp([tmp_path / "static", tmp_path / "nowhere"]) == "0"
