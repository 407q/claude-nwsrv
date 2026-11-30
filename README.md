# DapDock

USB ストレージとして接続する DAP（デジタルオーディオプレーヤー）を、
ブラウザから管理するためのセルフホスト型ソフトウェアです。Docker で動きます。

![ライブラリ](docs/screenshots/albums.png)

- **DAP ごとのライブラリ**: DAP の中のファイル・タグ・プレイリストが正本です。アルバム、アーティスト、曲、ジャンル、プレイリストの五つのビューで見られます。
- **デバイスの切り替え**: サイドバー最上部のメニューに、接続中の DAP が並びます。画面の差し色（アクセント）は、選んでいる DAP の色になります。
- **初期設定**: 未登録の DAP は、名前・色・保存形式・フォルダ構造・プレイリストの書き方を決めてから使い始めます。
- **形式の変換**: WAV、MP3、AAC、Vorbis、Opus、FLAC に対応します。DAP ごとの既定形式（「アップロードを既定で変換」付き）、トレイでのアルバム／曲ごとの指定、DAP 上の曲の変換ができます。
- **プレイリスト**: DAP 上の `.m3u8` / `.m3u` を読み書きします。拡張子・文字コード（UTF-8 / BOM 付き / Shift_JIS）・相対／絶対パス・区切り文字を DAP ごとに設定できます。
- **転送**: アルバム、曲、プレイリストを、接続中の別の DAP へ差分だけコピーします。転送のたびに「転送先の既定に変換」か「そのままの形式で送る」かを選べます。
- **再生できる上限**: DAP ごとにサンプリング周波数とビット数の上限を設定でき、超える曲は書き込みや転送のときに上限内へ収めます。
- **トレイ**: アップロードしたファイルと CD の取り込みは、まずトレイに入り、整えてから DAP に書き込みます。
- **CD 取り込み**: FLAC（2ch / 44.1 kHz / 16 bit）でトレイに送ります。曲名とジャケットは MusicBrainz から取得します。
- **メタデータの編集**: アルバム単位と曲単位（作曲者、ディスク、曲ごとのジャケットを含む）で、タグだけを書き換えます。ファイルは動かさず、フォルダの整理は「すべての曲を現在のフォルダ構造にそろえる」で一度に行います。
- **アルバムアーティストのないアルバム**: 曲ごとにアーティストが違うアルバムを一つにまとめ、「Various Artists」または「A、B、他N名」と表示します。

> USB マスストレージとして接続する DAP が対象です。Android の DAP の多くは MTP で接続するため、現在は扱えません。

画面の設計意図は [docs/DESIGN.md](docs/DESIGN.md) にまとめています。

## 画面

スクリーンショットはすべてモックアップデータです（`scripts/demo_seed.py` で再現できます）。

| | |
|---|---|
| ![アルバム](docs/screenshots/albums.png) | ![デバイス切り替え](docs/screenshots/switcher.png) |
| **アルバム**: 差し色は選んでいる DAP（NW-S310 = 緑） | **デバイス切り替え**: 接続中の DAP と、未登録の機器 |
| ![アーティスト](docs/screenshots/artists.png) | ![曲](docs/screenshots/songs.png) |
| **アーティスト**: オムニバスは Various Artists | **曲**: 列で並べ替え、行の丸で選ぶ |
| ![形式](docs/screenshots/songs-format.png) | ![プレイリスト](docs/screenshots/playlists.png) |
| **形式の変換**: 形式を選ぶと品質の段階が開く | **プレイリスト** |
| ![アルバム（オムニバス）](docs/screenshots/album-compilation.png) | ![曲の詳細](docs/screenshots/track.png) |
| **アルバムの編集** | **曲の詳細**: 形式を「変える」 |
| ![トレイ](docs/screenshots/tray.png) | ![トレイの形式](docs/screenshots/tray-format.png) |
| **トレイ（アップロード）**: 書き込むときの形式が「→」の先に出る | **既定 / そのまま / 形式の指定** |
| ![CD](docs/screenshots/cd.png) | ![CD なし](docs/screenshots/cd-empty.png) |
| **CD**: 確かめて「トレイに送る」 | **ディスクがない** |
| ![初期設定](docs/screenshots/setup.png) | ![DAP なし](docs/screenshots/no-dap.png) |
| **新しい DAP の初期設定**: 選んだ色がその場で差し色に | **DAP がない**: トレイと CD だけ使える |
| ![デバイス設定](docs/screenshots/device-settings.png) | ![アプリの設定](docs/screenshots/settings.png) |
| **デバイスの設定**: 保存形式、フォルダ構造とそろえる、プレイリストの書き方 | **アプリの設定** |
| ![転送](docs/screenshots/transfer-dialog.png) | ![CD が読めない](docs/screenshots/cd-empty.png) |
| **転送**: 変換は転送先の色、そのままは転送元の色 | **ディスクがない** |
| ![別の DAP](docs/screenshots/accent-a55.png) | ![ダーク](docs/screenshots/albums-dark.png) |
| **NW-A55 に切り替えると差し色が青に** | **ダークモード** |

<img src="docs/screenshots/mobile.png" width="240" alt="スマートフォン">

## 起動

```sh
docker compose up -d --build
```

ブラウザで `http://<ホスト>:8080` を開きます。索引・ジャケットのキャッシュ・トレイは `./data` に保存されます。

### コンテナに与える権限

USB ストレージのマウントと光学ドライブの読み取りには、ホストのデバイスへのアクセスが必要です。
`compose.yaml` は簡単さを優先して `privileged: true` と `/dev` のバインドを使っています。
権限を絞りたい場合は、次のように置き換えられます（ホストによっては AppArmor の調整も必要です）。

```yaml
    cap_add: [SYS_ADMIN]
    device_cgroup_rules:
      - "b 8:* rmw"     # SCSI ディスク（USB マスストレージ）
      - "b 11:* rmw"    # 光学ドライブ
    security_opt: ["apparmor:unconfined"]
```

マウントはコンテナの中で行われ、ホスト側には見えません。ホスト側の自動マウント（デスクトップ環境の
automount など）が同じボリュームを先にマウントしていると、DapDock からは書き込めないことがあります。

### 環境変数

| 変数 | 既定値 | 内容 |
|---|---|---|
| `DAPDOCK_DATA` | `/data` | 索引・キャッシュ・トレイの置き場所 |
| `DAPDOCK_MOUNT_ROOT` | `/mnt/dap` | DAP をマウントするディレクトリ |
| `DAPDOCK_CD_DEVICE` | `/dev/sr0` | 光学ドライブ。空にすると CD 機能を無効化 |
| `DAPDOCK_MB_CONTACT` | （空） | MusicBrainz に送る連絡先の初期値（画面の設定で変更可） |
| `DAPDOCK_OFFLINE` | （空） | 値を入れると、オンライン検索の初期値をオフにする |
| `DAPDOCK_SCAN_INTERVAL` | `2` | USB の検出間隔（秒） |
| `DAPDOCK_FAKE_DEVICES` | （空） | 開発用。カンマ区切りのディレクトリを USB ボリュームとして扱う |

## 使い方

| したいこと | 操作 |
|---|---|
| DAP を登録する | 差し込むと「新しい DAP」として現れる。初期設定をして「このデバイスで始める」 |
| 表示する DAP を替える | 左上のメニューから選ぶ（接続中のものだけが並ぶ） |
| マウント / 取り外し | 左上の名前の右のボタン。登録済みの機器は既定で自動マウント |
| 形式を変える | DAP の設定で既定の形式を、トレイの「→」の先の札でアルバムごとに、選択して「形式」で DAP 上の曲を |
| 曲を追加する | 画面のどこかへファイルやフォルダをドロップ（右上の `+` でも）→ トレイで整えて「書き込む」 |
| 情報を直す | ジャケットを押して、文字をそのまま書き換える。離れた時点で DAP のファイルに保存 |
| 曲を詳しく直す | 曲の行の右端「›」 |
| ジャケットを変える | ジャケットに画像をドロップ / 貼り付け / 選択 / オンライン検索。曲の行の左端で曲ごとの画像 |
| 別の DAP へ送る | ジャケットや曲を丸で選ぶ → 下の「転送」→ 行き先。アルバム・プレイリストのページにも「転送」 |
| プレイリストを作る | プレイリストのビューの先頭のカード、または選択中に「プレイリスト」→ 名前を入力 |
| プレイリストに足す | 選択中の「プレイリスト」、または曲の行の追加ボタン |
| CD を取り込む | サイドバーの CD を開き、内容を確認して「トレイに送る」→ トレイから DAP へ |
| フォルダを整理する | DAP の設定 →「すべての曲を現在のフォルダ構造にそろえる」 |
| DAP の中身を読み直す | デバイスの設定 →「読み直す」（マウント時には自動で差分を読む） |

### パステンプレート

`{albumartist}` `{album}` `{artist}` `{title}` `{year}` `{genre}` `{disc}` `{track}` `{discprefix}`
が使えます。`{track:02}` のように Python の書式指定も使えます。
`{discprefix}` は複数枚組のときだけ `2-` のように展開されます。
FAT/exFAT で使えない文字は `_` に置き換えられます。

既定値: `Music` / `{albumartist}/{album}/{discprefix}{track:02} {title}`

タグを直してもファイルは動きません。テンプレートを変えたあとや、既存のファイルをそろえたいときは、
デバイスの設定の「そろえる」で、すべての曲をテンプレートどおりに置き直します（プレイリストも書き直されます）。
アルバムアーティストのないアルバムは `Various Artists` のフォルダに入ります。

## 仕組み

```
app/
  main.py      HTTP API と静的ファイル配信（FastAPI）
  devices.py   lsblk + sysfs による USB ボリュームの検出、個体識別、mount/umount、自動スキャン
  index.py     DAP の中身の索引（スキャン）、M3U/M3U8 の読み書き
  ops.py       DAP 上のファイルへの編集、プレイリスト操作、DAP 間の転送
  tray.py      トレイ（アップロードと CD の一時置き場）と DAP への書き込み
  tags.py      タグとアートワークの読み書き（mutagen）
  art.py       ジャケットのキャッシュ（整形後の画像のハッシュで管理）
  paths.py     パステンプレート
  transcode.py 形式の定義と ffmpeg による変換
  cd.py        ioctl による TOC 読み取り、MusicBrainz Disc ID、cdparanoia + ffmpeg
  online.py    MusicBrainz / Cover Art Archive / iTunes Search API
  settings.py  アプリの設定
  jobs.py      デバイスごと・ドライブごとの直列ジョブ（編集と転送が同じ DAP に同時に書かない）
web/           ビルド工程のない素の HTML / CSS / JS
```

- **個体の識別**: USB のシリアル番号とファイルシステムの UUID の組で識別します。内蔵メモリと
  microSD を持つ DAP は 2 つのボリュームとして現れ、それぞれ登録できます。
  メーカー・モデルは USB ディスクリプタ（sysfs）から、無ければ SCSI の情報、USB ベンダー ID の順で取ります。
- **索引**: マウントすると DAP を走査し、サイズと更新時刻が変わったファイルだけタグを読み直します。
  アルバムは（アルバムアーティスト, アルバム名）でまとめます。
- **CD**: ドライブの TOC から MusicBrainz の Disc ID を自前で計算し（libdiscid と同じ算法）、照会は裏で行います。
  取り込みは `cdparanoia` で WAV にし、`ffmpeg` で FLAC（2ch / 44.1 kHz / 16 bit）に変換します。

## 開発

```sh
pip install -r requirements.txt
mkdir -p /tmp/dap1 /tmp/dap2
DAPDOCK_DATA=./data DAPDOCK_MOUNT_ROOT=/tmp/mnt DAPDOCK_FAKE_DEVICES=/tmp/dap1,/tmp/dap2 \
  uvicorn app.main:app --reload --port 8080
```

別の端末で `python scripts/demo_seed.py http://localhost:8080` を実行すると、
スクリーンショットと同じモックアップデータ（アルバム 15 枚、DAP 2 台、プレイリスト 4 つ、トレイに 2 枚）が入ります。
3 台目のディレクトリを渡しておくと、未登録の DAP として初期設定の画面を試せます。

`DAPDOCK_FAKE_DEVICES` に渡したディレクトリに `.fake-device.json`
（`{"vendor": "Sony", "model": "NW-S310", "label": "WALKMAN"}`）を置くと、その名前で現れます。
