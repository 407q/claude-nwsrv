# DapDock

USB ストレージとして接続する DAP（デジタルオーディオプレーヤー）を、
ブラウザから管理するためのセルフホスト型ソフトウェアです。Docker で動きます。

![ライブラリ](docs/screenshots/library.png)

- **DAP ごとのライブラリ**: DAP の中のファイル・タグ・プレイリストが正本です。DapDock はそれを読み取って、ジャケットの並ぶ画面に映します。
- **デバイスの切り替え**: サイドバー最上部のメニューから、表示する DAP を選びます。各 DAP にはニックネーム、色、保存先の構造（パステンプレート）を設定できます。
- **プレイリスト**: DAP 上の `.m3u8` / `.m3u` を読み書きします。作成、並べ替え、曲の追加と除外ができ、見つからない曲も表示されます。
- **転送**: アルバムやプレイリストを、別の DAP へ差分だけコピーします。
- **トレイ**: アップロードしたファイルと CD の取り込みは、まずトレイに入ります。タグやジャケットを整えてから DAP に書き込みます。
- **CD 取り込み**: FLAC（2ch / 44.1 kHz / 16 bit）で取り込みます。曲名とジャケットは MusicBrainz から取得します。
- **メタデータの編集**: アルバム単位と曲単位（作曲者、ディスク、曲ごとのジャケットを含む）で、DAP のファイルに直接書き込みます。

画面の設計意図は [docs/DESIGN.md](docs/DESIGN.md) にまとめています。

## 画面

スクリーンショットはすべてモックアップデータです（`scripts/demo_seed.py` で再現できます）。

| | |
|---|---|
| ![デバイス切り替え](docs/screenshots/switcher.png) | ![選択して転送](docs/screenshots/select-transfer.png) |
| **デバイス切り替え**: 点の形で状態（● マウント中 ○ 未マウント ◌ 未登録）、色で個体を表します | **選択と転送**: ジャケットを選ぶとアクションバーが浮かび、転送先を選べます |
| ![アルバム](docs/screenshots/album.png) | ![曲の詳細](docs/screenshots/track.png) |
| **アルバム**: 文字をそのまま書き換えると、DAP のファイルに保存されます | **曲の詳細**: 作曲者、ディスクと曲番号、曲ごとのジャケット、形式、ファイルの場所、所属するプレイリスト |
| ![プレイリスト](docs/screenshots/playlist.png) | ![見つからない曲](docs/screenshots/playlist-missing.png) |
| **プレイリスト**: つまみで並べ替えます | **既存のプレイリスト**: `\` 区切りの M3U も読めます。見つからない曲は ▲ で残ります |
| ![トレイ](docs/screenshots/tray.png) | ![トレイのアルバム](docs/screenshots/tray-album.png) |
| **トレイ（アップロード）**: ドロップしたものはここに届きます | **書き込む前に整える**: DAP 上のアルバムと同じ編集画面で、書き込み先の色の点が付きます |
| ![CD](docs/screenshots/cd.png) | ![転送中](docs/screenshots/transferring.png) |
| **CD**: 候補を切り替えて確認し、トレイ → 今の DAP へ | **転送中**: 転送元 → 転送先の点と進捗 |
| ![デバイス設定](docs/screenshots/device-settings.png) | ![アプリの設定](docs/screenshots/settings.png) |
| **デバイスの設定**: 色、容量、パステンプレートとプレビュー、プレイリストの置き場所と区切り | **アプリの設定**: テーマ、オンライン検索、CD、新しいデバイスの初期値 |
| ![閲覧のみ](docs/screenshots/offline-album.png) | ![ダーク](docs/screenshots/playlist-dark.png) |
| **未接続の DAP**: 索引で閲覧だけできます | **ダークモード** |

<img src="docs/screenshots/mobile.png" width="240" alt="スマートフォン"> <img src="docs/screenshots/mobile-album.png" width="240" alt="スマートフォンのアルバム">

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
| DAP を登録する | 差し込み、左上のメニューを開くと破線の点で現れる。押すと登録されて設定が開く |
| 表示する DAP を替える | 左上のメニューから選ぶ |
| マウント / 取り外し | 左上の名前の右のボタン。登録済みの機器は既定で自動マウント |
| 曲を追加する | 画面のどこかへファイルやフォルダをドロップ（右上の `+` でも）→ トレイで整えて「書き込む」 |
| 情報を直す | ジャケットを押して、文字をそのまま書き換える。離れた時点で DAP のファイルに保存 |
| 曲を詳しく直す | 曲の行の右端「›」 |
| ジャケットを変える | ジャケットに画像をドロップ / 貼り付け / 選択 / オンライン検索。曲の行の左端で曲ごとの画像 |
| 別の DAP へ送る | ジャケットの左上の丸で選ぶ → 下の「転送」→ 行き先。アルバム・プレイリストのページにも「転送」 |
| プレイリストを作る | サイドバーの「プレイリスト」の `+`、または選択中に「プレイリスト」→ 名前を入力 |
| プレイリストに足す | アルバムをサイドバーのプレイリストへドラッグ、または曲の行の追加ボタン |
| CD を取り込む | CD を入れてサイドバーの円盤を押し、内容を確認して「取り込む」 |
| DAP の中身を読み直す | デバイスの設定 →「読み直す」（マウント時には自動で差分を読む） |

### パステンプレート

`{albumartist}` `{album}` `{artist}` `{title}` `{year}` `{genre}` `{disc}` `{track}` `{discprefix}`
が使えます。`{track:02}` のように Python の書式指定も使えます。
`{discprefix}` は複数枚組のときだけ `2-` のように展開されます。
FAT/exFAT で使えない文字は `_` に置き換えられます。

既定値: `Music` / `{albumartist}/{album}/{discprefix}{track:02} {title}`

「編集したらテンプレートに合わせて移動」がオンだと、タグを直したときにファイル名とフォルダも追従し、
そのファイルを含むプレイリストも書き直されます。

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
スクリーンショットと同じモックアップデータ（アルバム 14 枚、デバイス 2 台、プレイリスト 3 つ、トレイに 2 枚）が入ります。

`DAPDOCK_FAKE_DEVICES` に渡したディレクトリに `.fake-device.json`
（`{"vendor": "Sony", "model": "NW-A306", "label": "WALKMAN"}`）を置くと、その名前で現れます。
