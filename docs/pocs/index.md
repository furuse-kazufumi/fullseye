---
layout: default
title: "PoC の事例"
description: "Fullseye の PoC の事例を、新しいものからまとめています。"
lang: ja
---

# PoC の事例

トップページから直接たどれる PoC の事例です。ViEW2026 の発表ページは過去の展示として凍結し、こちらの台帳からは追加しません。

## Contact

<a id="poc_rough_contact_scratch"></a>

### シール面の傷から流路を判定する

測定した溝の深さと接触時のすき間を三角溝の解析解と照合する。粗い測定では細い傷を見失い、細かい測定では流路が見つかる。

- [`poc_rough_contact_scratch`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rough_contact_scratch.py)
- [Figure](../articles/assets/poc/poc_rough_contact_scratch/01_scratch.png)

## DIC

<a id="poc_dic_stress"></a>

### 写真対で穴あき板の表面応力変化を測る

穴あき板のスペックル像から応力を推定し、Kirsch 解、無荷重の写真から求めた誤差の幅と照合する。

- [`poc_dic_stress`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dic_stress.py)
- [Figure](../articles/assets/poc/poc_dic_stress/stress.png)
