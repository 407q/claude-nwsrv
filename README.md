# DapDock

USB ストレージとして接続する DAP（デジタルオーディオプレーヤー）を、
ブラウザから管理するためのセルフホスト型ソフトウェアです。Docker で動きます。

![ライブラリ](docs/screenshots/albums.png)

- **DAP ごとのライブラリ**: DAP の中のファイル・タグ・プレイリストが正本です。アルバム、アーティスト、曲、ジャンル、プレイリストの五つのビューで見られます。
- **デバイスの切り替え**: サイドバー最上部のメニューに、接続中の DAP が並びます。画面の差し色（アクセント）は、選んでいる DAP の色になります。
- **初期設定**: 未登録の DAP は、名前・色・再生できる形式・保存形式・フォルダ構造・プレイリストの書き方を決めてから使い始めます。
- **形式の変換**: FLAC、ALAC、WAV、AIFF、MP3、AAC、Vorbis、Opus に変換できます。DAP ごとの既定形式（「アップロードを既定で変換」付き）、トレイでのアルバム／曲ごとの指定、DAP 上の曲の変換ができます。
- **プレイリスト**: DAP 上の `.m3u8` / `.m3u` を読み書きします。拡張子・文字コード（UTF-8 / BOM 付き / Shift_JIS）・相対／絶対パス・区切り文字を DAP ごとに設定できます。
- **転送**: アルバム、曲、プレイリストを、接続中の別の DAP へ差分だけコピーします。転送のたびに「転送先の既定に変換」か「そのままの形式で送る」かを選べます。
- **再生できる形式**: 「FLAC は 192 kHz / 24 bit まで」のように、形式ごとの上限を DAP ごとに設定できます。再生できない曲は、書き込みや転送のときに再生できる形へ変換します。DSD（DSF / DFF）、ALAC、WAV、AIFF にも対応しています。
- **タグの引き継ぎ**: 形式を変換しても、ReplayGain、歌詞、複数のアーティスト、MusicBrainz の ID など、変換先に書けるタグはすべて残します。
- **本体と SD カード**: 本体のメモリと SD カードは別々のデバイスとして扱い、取り外しは本体ごとまとめて行います。2 つめからの初期設定は、同じ本体の設定を写した状態から始まります。
- **音量の測定**: トレイに入った曲と、DAP にある曲の音量を測り、ReplayGain のタグを書きます（曲ごと・アルバムごと）。音は変わりません。
- **トレイ**: アップロードしたファイルと CD の取り込みは、まずトレイに入り、整えてから DAP に書き込みます。
- **CD 取り込み**: FLAC（2ch / 44.1 kHz / 16 bit）でトレイに送ります。曲名とジャケットは MusicBrainz から取得します。
- **メタデータの編集**: アルバム単位と曲単位（作曲者、ディスク、曲ごとのジャケットを含む）で、タグだけを書き換えます。ファイルは動かさず、フォルダの整理は「すべての曲を現在のフォルダ構造にそろえる」で一度に行います。
- **アルバムアーティストのないアルバム**: 曲ごとにアーティストが違うアルバムを一つにまとめ、「Various Artists」または「A、B、他N名」と表示します。
- **アーティストの参加作品**: アーティストを選ぶと、その人のアルバムの下に、参加しているコンピレーションや客演（`A feat. B` など）のアルバムが「参加作品」として並びます。
- **あいまい検索**: 打ち間違い（`harbr` → Harbor）、全角／半角、大文字／小文字、カタカナ／ひらがな、アクセント記号の違いを吸収して、近いものから順に並べます。
- **バックアップ**: マウント中の DAP の音楽ファイル（DAP ごとに入れる・入れないを選べます）を DAP 上のフォルダ構造のまま、設定・登録した DAP・索引・プレイリストと一緒に一つのアーカイブ（`.tar.zst`）にして、データとは別のディレクトリに保存します。自動作成、ダウンロード、ファイルからの読み込み、その時点への復元、別の DAP への書き戻しができます。

> USB マスストレージとして接続する DAP が対象です。Android の DAP の多くは MTP で接続するため、現在は扱えません。

画面の設計意図は [docs/DESIGN.md](docs/DESIGN.md) にまとめています。

## 画面

スクリーンショットはすべてモックアップデータです（`scripts/demo_seed.py` で再現できます）。

| | |
|---|---|
| ![アルバム](docs/screenshots/albums.png) | ![デバイス切り替え](docs/screenshots/switcher.png) |
| **アルバム**: 差し色は選んでいる DAP（NW-S310 = 緑） | **デバイス切り替え**: 接続中の DAP。本体と SD カードは別々に並び、未登録のものは破線の点 |
| ![アーティスト](docs/screenshots/artists.png) | ![参加作品](docs/screenshots/artist-guest.png) |
| **アーティスト**: オムニバスは Various Artists | **参加作品**: コンピレーションや客演も、その人の下に |
| ![曲](docs/screenshots/songs.png) | ![検索](docs/screenshots/search.png) |
| **曲**: 列で並べ替え、行の丸で選ぶ | **あいまい検索**: `harbr` でも Harbor が先頭に |
| ![形式](docs/screenshots/songs-format.png) | ![プレイリスト](docs/screenshots/playlists.png) |
| **形式の変換**: 形式を選ぶと品質の段階が開く | **プレイリスト** |
| ![アルバム（オムニバス）](docs/screenshots/album-compilation.png) | ![曲の詳細](docs/screenshots/track.png) |
| **アルバムの編集** | **曲の詳細**: 形式を「変える」、測った音量 |
| ![トレイ](docs/screenshots/tray.png) | ![トレイの形式](docs/screenshots/tray-format.png) |
| **トレイ（アップロード）**: 書き込むときの形式が「→」の先に出る | **既定 / そのまま / 形式の指定** |
| ![CD](docs/screenshots/cd.png) | ![CD なし](docs/screenshots/cd-empty.png) |
| **CD**: 確かめて「トレイに送る」 | **ディスクがない** |
| ![CD 読み込み中](docs/screenshots/cd-loading.png) | ![終わったら取り出す](docs/screenshots/cd-eject-after.png) |
| **読み込み中**: トレイを閉じた直後 | **終わったら取り出す**: 取り込み中の取り出しは予約になる |
| ![初期設定](docs/screenshots/setup.png) | ![DAP なし](docs/screenshots/no-dap.png) |
| **新しい DAP の初期設定**: 再生できる形式を、帯の長さで「ここまで」と決める | **DAP がない**: トレイと CD だけ使える |
| ![デバイス設定](docs/screenshots/device-settings.png) | ![転送](docs/screenshots/transfer-dialog.png) |
| **デバイスの設定**: 再生できる形式、保存形式、フォルダ構造、プレイリストの書き方 | **転送**: 変換は転送先の色、そのままは転送元の色。再生できない曲は先に知らせる |
| ![アプリの設定](docs/screenshots/settings.png) | ![バックアップ](docs/screenshots/backup.png) |
| **アプリの設定** | **バックアップ**: 音楽を入れるかどうかは DAP ごとに。音楽入り（♪）と索引だけの DAP |
| ![書き戻し](docs/screenshots/backup-write-back.png) | ![SD カードの初期設定](docs/screenshots/setup-sd.png) |
| **書き戻し**: どの DAP の音楽を、どの DAP へ | **SD カードの初期設定**: 同じ本体の設定を写して始まる |
| ![別の DAP](docs/screenshots/accent-a55.png) | ![ダーク](docs/screenshots/albums-dark.png) |
| **NW-A55 に切り替えると差し色が青に** | **ダークモード** |

<img src="docs/screenshots/mobile.png" width="240" alt="スマートフォン"> <img src="docs/screenshots/mobile-device.png" width="240" alt="スマートフォン（デバイスの設定）">

## はじめかた（Docker）

必要なもの: Linux のホスト、Docker（Compose v2 付き）。USB で DAP を、必要なら光学ドライブをホストにつなぎます。

```sh
git clone https://github.com/407q/claude-nwsrv.git dapdock
cd dapdock
docker compose up -d --build
```

ブラウザで `http://<ホスト>:8080` を開きます。DAP を差し込むと「新しい DAP」として現れるので、初期設定をして「このデバイスで始める」を押します。

- イメージのビルドの中で Web UI（React）もビルドされます。ホストに Node.js は要りません。
- 索引・ジャケットのキャッシュ・トレイは `./data` に、バックアップは `./backups` に保存されます。バックアップには音楽ファイルも入るので、`compose.yaml` の `./backups` を容量に余裕のあるディスク（できれば `./data` とは別のディスク）に向けておくのがおすすめです。
- 更新するときは `git pull` のあと、もう一度 `docker compose up -d --build` を実行します。`./data` と `./backups` はそのまま引き継がれます。
- 手元でビルドしたくない場合は、`main` から自動で作られるイメージ `ghcr.io/407q/claude-nwsrv`（`linux/amd64` と `linux/arm64`）を使えます。`docker compose pull && docker compose up -d` で取得・更新できます。タグは `latest` と、コミットごとの `sha-<短いハッシュ>` です。
- ログは `docker compose logs -f dapdock` で見られます。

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
| `TZ` | `Asia/Tokyo`（compose.yaml） | タイムゾーン。バックアップのファイル名と表示の時刻に使う |
| `DAPDOCK_DATA` | `/data` | 索引・キャッシュ・トレイの置き場所 |
| `DAPDOCK_BACKUP_DIR` | `/backups` | バックアップの置き場所。`DAPDOCK_DATA` とは別に指定する |
| `DAPDOCK_MOUNT_ROOT` | `/mnt/dap` | DAP をマウントするディレクトリ |
| `DAPDOCK_CD_DEVICE` | `/dev/sr0` | 光学ドライブ。空にすると CD 機能を無効化 |
| `DAPDOCK_MB_CONTACT` | （空） | MusicBrainz に送る連絡先の初期値（画面の設定で変更可） |
| `DAPDOCK_OFFLINE` | （空） | 値を入れると、オンライン検索の初期値をオフにする |
| `DAPDOCK_SCAN_INTERVAL` | `2` | USB の検出間隔（秒）。カーネルの uevent が届く環境では抜き差しをその場で検出するので使わず、60 秒ごとの確認だけになる |
| `DAPDOCK_WEB` | `<リポジトリ>/web` | ビルド済み Web UI の場所（Docker イメージでは `/app/web`） |
| `DAPDOCK_FAKE_DEVICES` | （空） | 開発用。カンマ区切りのディレクトリを USB ボリュームとして扱う |

## 使い方

| したいこと | 操作 |
|---|---|
| DAP を登録する | 差し込むと「新しい DAP」として現れる。初期設定をして「このデバイスで始める」 |
| 表示する DAP を替える | 左上のメニューから選ぶ（接続中のものだけが並ぶ） |
| 音量をそろえる | トレイに入った曲は自動。DAP にある曲は、DAP の設定の「測る」。DAP 側の ReplayGain をオンにする |
| マウント / 取り外し | 左上の名前の右のボタン。同じ本体の SD カードも一緒に外れる。登録済みの機器は既定で自動マウント |
| 探す | 上の検索欄（`/` キーでも）。アルバム・曲・アーティスト・ジャンルの各ビューで効く |
| ある人の参加作品を見る | アーティストのビューでその人を選ぶ。自分のアルバムの下に「参加作品」 |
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
| バックアップする / 戻す | 左下の歯車 → バックアップ。「今すぐ作る」、↓ でダウンロード、「戻す」を 2 回押して復元、「→」で別の DAP へ書き戻し |

### バックアップ

バックアップは一つの `.tar.zst`（tar を [Zstandard](https://facebook.github.io/zstd/) で圧縮したもの）です。中はこうなっています。

| 中身 | アーカイブの中の場所 |
|---|---|
| 目録（作成日時、DAP ごとの曲数・音楽が入っているか） | `manifest.json`（先頭） |
| アプリの設定 | `settings.json` |
| 登録した DAP（名前・色・再生できる形式・保存形式・フォルダ構造・プレイリストの書き方など） | `devices.json` |
| DAP ごとの索引（アルバム、曲のタグとパス、プレイリスト） | `library/<DAP>.json` |
| サーバーのジャケットキャッシュ（「ジャケットも含める」をオンにしたときだけ） | `art/*.jpg` |
| 音楽ファイル（曲・プレイリスト・ジャケット画像・歌詞 `.lrc`／`.cue`）。DAP 上のフォルダ構造と更新日時のまま | `files/<DAP の名前>/…` |

**置き場所**: `DAPDOCK_BACKUP_DIR`（Docker では `./backups`）。`DAPDOCK_DATA` とは別の場所なので、別のディスクに置けますし、データが壊れてもバックアップは残ります。各アーカイブの横には目録の写し（`….tar.zst.json`）があり、一覧はそれを読みます。

**圧縮**: 設定の「圧縮」で選べます。全コアを使い、離れた位置の重複も探します（long distance matching）。

| 設定 | zstd レベル | 速さの目安（4 コア） | 向いている使い方 |
|---|---|---|---|
| 速い | 3 | 500 MB/s 前後 | 大きなライブラリを頻繁にバックアップする |
| 標準（既定） | 9 | 120 MB/s 前後 | ふだん。12〜15 と比べて大きさは 1% ほどしか違わず、3〜10 倍速い |
| 最大 | 19 | 3 MB/s 前後 | ほとんど変わらないライブラリ。10 GB で 1 時間近くかかる |

FLAC・MP3・AAC はそれ自体がすでに圧縮されているので、どの形式・どのレベルでも縮むのは数 % です（手元の計測では FLAC 0.2%、MP3 2.5%、AAC 6%）。よく縮むのは WAV（約 35%）や JSON などの非圧縮のデータです。

**手で展開する**: DapDock がなくても開けます。

```sh
tar --zstd -xf dapdock-20261130-045855.tar.zst        # GNU tar（zstd コマンドが必要）
zstd -dc dapdock-20261130-045855.tar.zst | tar -x     # 同じこと
```

Windows や macOS では、PeaZip や 7-Zip ZS など zstd に対応したツールで開けます。`files/<DAP の名前>/` の下が DAP の中身そのものです。

**作る・残す**
- 音楽が入るのは、作成したときに**マウントしていた DAP** だけです。一覧ではそういう DAP に音符の印が付きます。印のない DAP は索引だけです。
- 設定画面の「+◯ GB」は、いま作った場合に増える大きさ（圧縮前）です。保存先の空き容量が足りないときは作成を始めずに止めます。作成中はサイドバーと設定画面に進み具合が出ます。
- 自動バックアップの既定は「毎週」で、前回から何か変わったときだけ作られます。「残す数」（既定 3）を超えた古いものから消えます。手で作ったものは消えません。音楽を含めると 1 個がほぼライブラリの大きさになるので、残す数は空き容量と相談して決めてください。

**戻す**
- **戻す**と、設定・DAP の登録・索引がその時点に戻ります（その後に登録した DAP はそのまま残ります）。さらに、マウント中の DAP には、なくなっていた音楽ファイルとプレイリストが同じフォルダへ書き戻されます。追加するだけで、DAP 上のファイルを消したり上書きしたりはしません。
- 行の「→」（書き戻す）を押すと、ある DAP の音楽を、マウント中の好きな DAP へ書き戻せます。買い替えた DAP に前の DAP の中身を入れるときに使います。こちらも追加だけです。
- 戻す直前の状態は「戻す前」として自動で保存されるので（こちらは音楽なし）、戻したことも取り消せます。
- 別のサーバーへ移すときは、ダウンロードした `.tar.zst` を新しいサーバーで「ファイルを読み込む」→「戻す」。

### あいまい検索

検索は DB に索引を作らず、DAP ごとに曲名・アーティスト・アルバム・作曲者・ジャンルを正規化した文字列をメモリに持ち、
[RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) で照合します（2 万曲で 1 回 15 ms ほど）。
ライブラリが変わったあとの最初の検索で作り直すだけなので、データベースは大きくなりません。
3 文字以下の語は書いたとおりに含むものだけ、それより長い語は 1〜2 文字の打ち間違いまで拾います。
空白で区切った語はすべてを満たすもの（AND）に絞ります。

## パステンプレート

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
  main.py      HTTP API とビルド済み Web UI の配信（FastAPI）
  devices.py   lsblk + sysfs による USB ボリュームの検出、個体識別、mount/umount、自動スキャン
  index.py     DAP の中身の索引（スキャン）、M3U/M3U8 の読み書き
  ops.py       DAP 上のファイルへの編集、プレイリスト操作、DAP 間の転送
  tray.py      トレイ（アップロードと CD の一時置き場）と DAP への書き込み
  tags.py      タグとアートワークの読み書き（mutagen）
  loudness.py  音量の測定（ReplayGain、ffmpeg の ebur128）
  tagmap.py    形式ごとに違うタグの名前の対応表（変換しても残すため）
  art.py       ジャケットのキャッシュ（整形後の画像のハッシュで管理）
  paths.py     パステンプレート
  transcode.py 形式の定義と ffmpeg による変換
  cd.py        ioctl による TOC 読み取り、MusicBrainz Disc ID、cdparanoia + ffmpeg
  online.py    MusicBrainz / Cover Art Archive / iTunes Search API
  settings.py  アプリの設定
  jobs.py      デバイスごと・ドライブごとの直列ジョブ（編集と転送が同じ DAP に同時に書かない）
  hub.py       状態の変化を画面に知らせる（Server-Sent Events、/api/events）
  uevent.py    カーネルの uevent（USB の抜き差しや CD の出し入れ）を受け取る
  search.py    あいまい検索（RapidFuzz、索引はメモリ上だけ）
  backup.py    バックアップ（tar + zstd）の作成・一覧・復元・書き戻しと自動作成
frontend/      Web UI（React + TypeScript + Vite）。見た目は src/styles.css（DESIGN.md のトークン）
  src/store.ts       画面の状態（zustand）、サーバーから届く状態の反映、API 呼び出し
  src/views/         サイドバー、アルバム、アーティスト／ジャンル、曲、プレイリスト、トレイ、CD、初期設定
  src/sheets/        右から出るシート（アルバム、曲、ジャケット検索、デバイス設定、アプリ設定とバックアップ）
  src/components/    共通の部品（その場で書き換える欄、ポップオーバー、形式の選択など）
web/           frontend のビルド結果（Git には入れない。Docker イメージの中で作られる）
```

- **個体の識別**: USB のシリアル番号とファイルシステムの UUID の組で識別します。内蔵メモリと
  microSD を持つ DAP は 2 つのボリュームとして現れ、それぞれ登録できます。
  メーカー・モデルは USB ディスクリプタ（sysfs）から、無ければ SCSI の情報、USB ベンダー ID の順で取ります。
- **索引**: マウントすると DAP を走査し、サイズと更新時刻が変わったファイルだけタグを読み直します。
  アルバムは（アルバムアーティスト, アルバム名）でまとめます。
- **CD**: ドライブの TOC から MusicBrainz の Disc ID を自前で計算し（libdiscid と同じ算法）、照会は裏で行います。
  取り込みは `cdparanoia` で WAV にし、`ffmpeg` で FLAC（2ch / 44.1 kHz / 16 bit）に変換します。

## 開発

サーバー（Python 3.12+）と Web UI（Node.js 20.19+ / 22.12+）を別々に動かします。

```sh
pip install -r requirements.txt
mkdir -p /tmp/dap1 /tmp/dap2
DAPDOCK_DATA=./data DAPDOCK_BACKUP_DIR=./backups DAPDOCK_MOUNT_ROOT=/tmp/mnt DAPDOCK_FAKE_DEVICES=/tmp/dap1,/tmp/dap2 \
  uvicorn app.main:app --reload --port 8080 --timeout-graceful-shutdown 2
```

```sh
cd frontend
npm ci
npm run dev        # http://localhost:5173 （/api は :8080 へ転送）
```

`npm run build` で型チェックをしてから `web/` に書き出し、`:8080` からも同じ UI が開けるようになります。
`web/` がないまま `:8080` を開くと、ビルドを促す一文だけが返ります。

別の端末で `python scripts/demo_seed.py http://localhost:8080` を実行すると、
スクリーンショットと同じモックアップデータ（アルバム 15 枚、DAP 2 台、プレイリスト 4 つ、トレイに 2 枚）が入ります。
3 台目のディレクトリを渡しておくと、未登録の DAP として初期設定の画面を試せます。

`DAPDOCK_FAKE_DEVICES` に渡したディレクトリに `.fake-device.json`
（`{"vendor": "Sony", "model": "NW-S310", "label": "WALKMAN"}`）を置くと、その名前で現れます。

### テスト

```sh
scripts/smoke.sh
```

使い捨てのデータディレクトリと仮想 DAP 2 台でサーバーを起動し、`demo_seed.py` でモックデータを入れてから
`scripts/smoke_check.py` で結果を確かめます（DAP への書き込み、コンピレーション、トレイ、プレイリスト、
あいまい検索、音楽ファイル込みのバックアップ）。ffmpeg と `requirements.txt` のパッケージが要ります。

GitHub Actions では、PR ごとに `.github/workflows/test.yml` が走ります。Web UI の型チェックとビルド、
このスモークテスト、Docker イメージのビルドと起動確認の 3 つです。
`main` への push では同じテストが通ってから、イメージが ghcr.io に公開されます（`image.yml`）。
