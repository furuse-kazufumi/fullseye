---
op: rgb3_to_gray
dim: 2d
category: color
in: color
out: image
halcon: rgb3_to_gray
gpu: 鎖の中だけ(許可リスト)
examples: [gallery2d_color_artistic]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# rgb1_to_gray — 2D `color` op

- `rgb1_to_gray` の互換別名は `rgb3_to_gray`。

[`rgb1_to_gray`](rgb1_to_gray.md)

## 使い方

RGB 画像を輝度（グレースケール）に変換する。HALCON の ``rgb1_to_gray`` / ``rgb3_to_gray``（RGB 画像をグレースケール画像に変換する）の両方が、 このひとつの実装に割り当てられている。
