"""The new operators of 1.4.1 and 1.4.2 are found by everyday words, and requests for something else keep their answer."""
import pytest

import fullseye

FOUND = [
    ("is a person too close to the robot", "separation_check"),
    ("人がロボットに近すぎないか", "separation_check"),
    ("robot safety distance check", "separation_check"),
    ("ロボットと人の距離", "separation_check"),
    ("draw the area around the robot that cameras see", "separation_picture"),
    ("安全距離の図", "separation_picture"),
    ("make a depth picture from a mesh", "depth_image"),
    ("render depth camera image", "depth_image"),
    ("深度カメラの絵を作る", "depth_image"),
    ("add realistic noise to a depth image", "depth_noise"),
    ("深度画像に雑音を足す", "depth_noise"),
    ("measure hole diameter in a section", "section_holes"),
    ("断面の穴の直径", "section_holes"),
    ("長穴の幅", "section_holes"),
    ("wall thickness between two holes", "section_holes"),
    ("diameter of a bore from a cut mesh", "section_holes"),
    ("show the zone around the robot where people must not stand", "separation_picture"),
    ("メッシュから深度画像を作る", "depth_image"),
    # 1.4.2
    ("open a sound recording", "read_wav_channels"),
    ("録音ファイルを開く", "read_wav_channels"),
    ("calibrate a microphone recording to pascal", "calibrate_sound_pressure"),
    ("騒音計の校正", "calibrate_sound_pressure"),
    ("when was the machine loud", "signal_level_intervals"),
    ("音がうるさかった時間", "signal_level_intervals"),
    ("sound spectrogram with a frequency axis", "spectrogram_calibrated"),
    ("音のスペクトログラム", "spectrogram_calibrated"),
    ("bend angle of a sheet metal part", "bent_sheet"),
    ("曲げた板の展開長", "bent_sheet"),
    ("thinnest wall of a cross section", "section_wall_thickness"),
    ("断面の一番薄い所の肉厚", "section_wall_thickness"),
]
OTHER = [
    "calibrate a camera",
    "unfold a mesh",
    "remove noise from an image",
    "wall thickness in a CT volume",
    "画像の雑音を取り除く",
    "鋼板の画像の傷",
    "write a wav file",
    "measure hole diameter in an image",
    "denoise a depth image",
    "depth from stereo images",
    "robot arm distance to obstacle",
    "fill holes in a mesh",
    "distance between two cars",
    "画像の穴の直径",
]
NEW = {op for _, op in FOUND}


@pytest.mark.parametrize("words,name", FOUND)
def test_everyday_words_find_the_operator(words, name):
    assert name in [row["op"] for row in fullseye.op_find(words, limit=2)]


@pytest.mark.parametrize("words", OTHER)
def test_a_request_for_something_else_does_not_begin_with_a_new_operator(words):
    rows = fullseye.op_find(words, limit=1)
    assert rows and rows[0]["op"] not in NEW
