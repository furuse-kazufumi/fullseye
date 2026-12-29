# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the suggestion box takes out of a text: exactly what it took out before, in a time that grows with the length and not with its square."""
import random
import time

import pytest

import _redact_before as before
import fullseye_suggest as now
import studio_ask

WORDS = ["a", "b1", "Z", "_", "-", ".", "/", "\\", "\\\\", "@", ":", "=", "==", "は", "が", " ", "\n", "\r", "\t", "'", '"', "`", "「", "」", "“", "”", "’", "s", ",", ";", "(", ")", "[",
         "]", "{", "<", ">", "|", "*", "token", "api key", "api_key", "API-KEY", "access key", "private key", "password", "passwort", "pass", "pwd", "Auth",
         "authorization", "credentials", "पासवर्ड", "पास", "パスワード", "密码", "비밀번호", "is", "is ", "IS-", " is ", " : ", " = ", "は ", "Bearer ", "sk-", "ghp_", "x" * 13,
         "a1b2" * 8, "9" * 20, "A" * 31, "AKIA", "eyJ", "1.2.3.4", "fe80:", "::1", "me@x.org", "a@b.c+", "https://", "https://furuse.work/", "file:///", "file:", "C:\\",
         "C:" + "/Users/", "~/", "~", "/home/", "/Users/", "/home/taro/", "home/", "mnt/", "Users", "//srv/x/", "\\\\srv\\x\\", ".png", ".PNG", ".png ", ".txt: ", ".jpe", ".gz(",
         ".txt_", "名前.tif", "é", "\u017f", "\u212a", "\u0130", "\u0130s", "\u0131", "\u0301", "PASS_WORD=", "MY_VAR=", "$env:X=", "<…>", "<…>/", "[…]", "\x01", "1",
         "tarou", "hunter2-hunter", "-----BEGIN A-----", "-----END A-----", "\u3000", "ｔｏｋｅｎ", "．", "😀", "one two three four"]
#: Texts without a gap, or with the beginnings of paths and secrets one after the other: each of them took the square of its length in one of the steps.
LONG = ["a", "あ", "a.", "a-", "a_", "a1/", "a\\", "ab:", "a@", "token", "token-は", "=", "../", "://", "~/", "/a", "~/a ", "/a/b ", "C:\\a ", "a.png", "is-", "api-"]


@pytest.fixture(autouse=True)
def person(monkeypatch):
    monkeypatch.setenv("FULLSEYE_TEST_PASSWORD", "hunter2-hunter")
    monkeypatch.setenv("USERNAME", "tarou")


def same(text, strict):
    assert now._redact(text, ("cat",), strict) == before._redact(text, ("cat",), strict), repr(text)
    assert studio_ask._hide(text) == before._hide(text), repr(text)
    assert studio_ask._hide_file_names(text, "f") == before._hide_file_names(text, "f"), repr(text)


@pytest.mark.parametrize("seed", range(4))
def test_random_texts_lose_exactly_what_they_lost_before(seed):
    rnd, hidden = random.Random(seed), 0
    for n in range(4000):
        words = WORDS if n % 3 == 0 else rnd.sample(WORDS, rnd.randint(2, 9))
        text = "".join(rnd.choice(words) for _ in range(rnd.randint(1, rnd.choice((6, 14, 50)))))
        same(text, n % 2 == 0)
        hidden += now.MARK in now._redact(text)
    assert hidden > 1500


def test_a_text_that_is_cut_at_each_place_of_a_mail_a_path_or_a_key():
    parts = ("me.and+you@mail.example.org", "C:" + "\\Users\\taro\\Desktop\\scan one.png", "/home/taro/data/a.b/scan.tar.gz", "~/x/y.csv", "one/two/three/f.jpeg", "10.20.30.40:80",
             "api key: abcdefgh", "パスワードはhimitsu", "my-token-is-x", "पासवर्ड: abc", "MY_KEY='a b'", "sk-" + "ab12" * 6, "Zm9v" * 7 + "1234==", "https://a.example/x?y=1")
    for part in parts:
        for cut in range(len(part) + 1):
            for gap in ("", "\n", " ", "。", "あ", "-", ".", "="):
                same(part[:cut] + gap + part[cut:], cut % 2 == 0)
                same("あ" + part[cut:] + gap + part[:cut], cut % 2 == 1)


def quickest(text):
    times = []
    for _ in range(3):
        start = time.perf_counter()
        now._redact(text, strict=True)
        times.append(time.perf_counter() - start)
    return min(times)


@pytest.mark.parametrize("part", LONG)
def test_twelve_times_the_length_takes_about_twelve_times_the_time(part):
    """Within one run: 200000 characters against 16000. In proportion that is 12.5; by the square it would be 156."""
    short, long = ((part * n)[:n] for n in (16_000, 200_000))
    if quickest(long) >= 40 * quickest(short):                   # a second look when the computer was busy
        assert quickest(long) < 40 * quickest(short)
