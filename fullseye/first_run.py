"""初回案内の原本と CLI 表示 / First-run guide source and CLI rendering."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Text:
    """案内の英日対訳 / English and Japanese guide text."""

    en: str
    ja: str

    def in_lang(self, lang: str) -> str:
        return self.ja if lang == "ja" else self.en


@dataclass(frozen=True)
class Step:
    """コマンド・確認・復旧の組 / Commands, expected results and recovery."""

    title: Text
    commands: tuple[str, ...]
    expected: Text
    recovery: Text


DESCRIPTION = Text(
    "Fullseye processes images and measures 3D data with typed operators.",
    "Fullseye は型付き演算子で画像処理と 3 次元計測を行います。",
)
INSTALL = Step(
    Text("Install Fullseye", "Fullseye をインストールする"),
    ('python -m pip install fullseye', 'python -m fullseye --version'),
    Text("The version command prints the installed Fullseye version. Studio is included in the standard install.",
         "バージョン表示で導入を確認できます。標準インストールに Studio が含まれます。"),
    Text("Use Python 3.11 or newer. Activate the environment you installed into and rerun the version check.",
         "Python 3.11 以降を使い、インストール先の環境を有効にしてバージョンを再確認します。"),
)
EXTRAS = Step(
    Text("Add optional backends as needed", "必要な追加バックエンドを入れる"),
    ('python -m pip install "fullseye[opencv]"',),
    Text("This example adds OpenCV operators to the same environment.",
         "この例では同じ環境に OpenCV 系の演算子が加わります。"),
    Text("If a backend is missing, install the extra named in the diagnostic. Use the standard install for the image example below.",
         "バックエンドが足りない時は診断に示された extra を入れます。下の画像の例には標準インストールを使えます。"),
)
DATA_KIND_HELP = Text(
    "A data kind tells you what a value is, such as an image, a region or a table, "
    "and an operator's data kinds tell you what it takes and gives back.",
    "データ種は画像、領域、表など値の種類を表し、演算子がどの種類を受け取り何を返すかを示します。",
)
STUDIO = Step(
    Text("Open Studio and load an image", "Studio を起動して最初の画像を開く"),
    ("fullseye-studio", "python -m studio"),
    Text("The first start can take a minute or two before the window appears, while Studio unpacks its help pages. "
         "Studio then shows the bundled coins image. Press Ctrl+O or use File > Open image to load your own.",
         "初回の起動では説明のページを展開するので、窓が出るまで 1 分から 2 分かかる事があります。"
         "その後、同梱のコイン画像が表示されます。手元の画像は Ctrl+O または「ファイル → 画像を開く」で読み込みます。"),
    Text("Use the second command if the Studio launcher is missing. If the window still fails to open, use the diagnosis step.",
         "起動コマンドが見つからない時は 2 行目を使います。画面が開かない時は診断の手順に進みます。"),
)
SEARCH = Step(
    Text("Find an operator and check its contract", "演算子を探して契約を確認する"),
    ("fullseye ops --search gaussian", "fullseye has gaussian"),
    Text("Search returns matches across the operator tiers. It matches part of an operator name, HALCON name or category, so search for one English word. Names use HALCON-style spellings such as `sub_pix` for subpixel. Use `fullseye ops --data-kind region` to filter by input data kind. The `has` command takes the exact operator name and shows its input and output data kinds and how to call it. " + DATA_KIND_HELP.en,
         "検索は全層を対象に、演算子の名前・HALCON 名・分類の一部を照合します。英語の 1 語で探します。名前は HALCON 流の綴りです(例: サブピクセルは `sub_pix`)。`fullseye ops --data-kind region` で入力データ種を絞れます。`has` は正確な名前で引き、演算子の入出力データ種と呼び出し方を表示します。" + DATA_KIND_HELP.ja),
    Text("Zero matches does not mean the operator is absent. Apart from showing, reading and saving a picture, Japanese and phrases rarely match a name. The command then lists the five functions closest in meaning. `fullseye search \"remove noise\"` goes there directly and also takes Japanese; `fullseye-rag search \"remove noise\"` adds filters and more rows. Check the required backend and match each output data kind to the next input data kind.",
         "0 件は演算子が無いという意味ではありません。ここでは、画像の表示・読み込み・保存のほかは日本語も 2 語以上も、名前にはほとんど当たりません。その時は、意味の近い機能を 5 件出します。`fullseye search \"ノイズ除去\"` なら初めから意味で探します。`fullseye-rag search \"ノイズ除去\"` は絞り込みと件数も選べます。必要なバックエンドと、前段と次段でデータ種がつながるかを確認します。"),
)
PIPELINE = Step(
    Text("Run an image pipeline", "画像パイプラインを実行する"),
    ("fullseye pipeline image.png result.png --ops gaussian,sobel_mag", "fullseye show result.png"),
    Text("Use a local PNG or JPEG image as `image.png` (change the name in the command). A color image is read as grayscale. The example prints the stage names and output shape and writes the filtered image to `result.png`. The second command shows it in a window; `--show` on the first one does both. The window closes by itself when the terminal or the AI client is closed.",
         "手元の PNG か JPEG の画像を `image.png` として使います(コマンドの名前を書き換えます)。カラーの画像は灰色に直して読みます。段の名前と出力形状が表示され、処理画像が `result.png` に保存されます。2 行目はその画像を窓に表示します。1 行目に `--show` を付けると 1 回で済みます。窓は、端末か AI のクライアントを閉じると自分で閉じます。"),
    Text("If the input cannot be read, check its path. If a stage fails, check its operator contract and fix the input before retrying. If no window opens, the answer of the second command says why.",
         "画像を読めない時はパスを確認します。段が失敗した時は演算子の契約を調べ、入力を修正してから再試行します。窓が開かない時は、2 行目の答えに理由が出ます。"),
)
MCP = Step(
    Text("Connect an MCP client", "MCP クライアントを接続する"),
    ("fullseye-mcp --demo", "fullseye guide --mcp-config generic"),
    Text("The demo prints a sample MCP session. The second command prints the stdio server entry as JSON. Use the client-specific commands below to print complete JSON snippets and merge the `fullseye` entry into any existing server settings.",
         "デモは MCP セッション例を表示します。2 行目は stdio サーバーの設定を JSON で表示します。下のクライアント別コマンドで JSON 全体を表示し、既存のサーバー設定に `fullseye` の項目を追加します。"),
    Text("After registration, the client should list Fullseye's tools. If it cannot connect, approve the project server where prompted, or regenerate the entry from the installed Python environment and check the server's stderr.",
         "登録後はクライアントに Fullseye のツールが表示されます。接続できない時は、求められたらプロジェクトのサーバーを承認します。インストール先の Python 環境で設定を再表示し、サーバーの標準エラーも確認します。"),
)
RAG = Step(
    Text("Search the documentation", "文書を検索する"),
    ('fullseye-rag search "edge detection"',),
    Text("The local search finds operators by meaning, not only by name, in Japanese, English, Chinese, Korean, German or Hindi. It prints the number of matches, the top rows with documentation references, and a suggested next command.",
         "ローカル検索は名前だけでなく意味で演算子を探します(日本語・英語・中国語・韓国語・ドイツ語・ヒンディー語)。当たった数と、上位の演算子と文書の参照先、次に打つコマンドの案を表示します。"),
    Text("Try a different phrase or English if results are sparse, and add `-k 20` for more rows. Read each summary before following the suggested command. Bare `fullseye-rag` installs the optional RAG skill. Use the `search` subcommand for lookup.",
         "候補が少ない時は別の言葉か英語で引き直し、`-k 20` で行を増やします。次に打つコマンドの案に従う前に、各行の要約を読みます。引数なしの `fullseye-rag` は任意の RAG スキルをインストールします。検索には `search` を使います。"),
)
DOCTOR = Step(
    Text("Diagnose startup", "起動環境を診断する"),
    ("fullseye doctor", "fullseye doctor --json"),
    Text("The first command prints startup checks under a summary line. Lines marked `[ACTION]` are problems to fix. "
         "When there is one, both commands exit with code 1: this reports the problem and does not mean the command failed. "
         "The second returns the same diagnostics as JSON, where those findings have the status `warning`.",
         "1 行目は件数のまとめと起動診断を表示します。`[ACTION]` の行は直すべき問題です。1 つでもあると、"
         "どちらのコマンドも終了コード 1 で終わります。これは問題があるという知らせで、コマンドの失敗ではありません。"
         "2 行目は同じ診断を JSON で返し、その問題の status は `warning` です。"),
    Text("Follow the reported actions. If `fullseye` is missing from PATH, use the module entry point below with the same arguments.",
         "診断に表示された対処に従います。PATH に `fullseye` がない時は下のモジュール起動に同じ引数を渡します。"),
)
ENTRY = Step(
    Text("Read the guide without console scripts on PATH", "起動コマンドが PATH にない時に案内を開く"),
    ("python -m fullseye guide", "python -m fullseye guide --for-llm"),
    Text("The first command shows the human guide. The second prints the agent guide as Markdown.",
         "1 行目は人向けの案内、2 行目はエージェント向けの Markdown を表示します。"),
    Text("If Python cannot find the module, run both commands with the Python of the environment where Fullseye is installed. A wheel also includes `fullseye/llms.txt`.",
         "モジュールが見つからない時は、Fullseye を入れた環境の Python で 2 つのコマンドを打ちます。wheel にも `fullseye/llms.txt` が入っています。"),
)
# 起動コマンドの形のエージェント向けの案内(引数なしの表示と README) / The launcher form of the agent guide.
AGENT_GUIDE = "fullseye guide --for-llm"

STEPS = (INSTALL, EXTRAS, STUDIO, SEARCH, PIPELINE, MCP, RAG, DOCTOR, ENTRY)
GUIDE = "fullseye guide"
SETUP = "fullseye setup --yes"


@dataclass(frozen=True)
class Client:
    """確認済みの JSON 設定 / Verified JSON configuration and provenance."""

    name: str
    path: str
    source: str
    settings: dict | None = None
    toml: bool = False
    register: str = ""
    check: str = ""


# 公式資料の確認台帳の日付 / Date of verification in the supplied official-source ledger.
MCP_VERIFIED = "2026-12-18"
MCP_CLIENTS = {
    "qwen": Client("Qwen Code", "~/.qwen/settings.json",
                   "https://qwenlm.github.io/qwen-code-docs/en/users/features/mcp/",
                   register="qwen mcp add --scope user fullseye fullseye-mcp", check="qwen mcp list"),
    "claude": Client("Claude Code", ".mcp.json", "https://code.claude.com/docs/en/mcp",
                     {"type": "stdio"},
                     register="claude mcp add --scope user fullseye -- <absolute path of python> -P -m fullseye.mcp",
                     check="claude mcp list"),
    "gemini": Client("Gemini CLI", "~/.gemini/settings.json",
                     "https://geminicli.com/docs/tools/mcp-server/",
                     register="gemini mcp add --scope user fullseye fullseye-mcp", check="gemini mcp list"),
    "cursor": Client("Cursor", ".cursor/mcp.json", "https://docs.grok.com/build/agents-window/mcp",
                     {"type": "stdio"}),
    "vscode": Client("VS Code Copilot", ".mcp.json",
                     "https://code.visualstudio.com/docs/agents/reference/mcp-configuration",
                     {"type": "stdio", "tools": ["*"]}),
    "copilot-cli": Client("GitHub Copilot CLI", "~/.copilot/mcp-config.json",
                          "https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers",
                          {"type": "local", "tools": ["*"]}),
}
MCP_CLIENTS["codex"] = Client("Codex CLI", "~/.codex/config.toml",
                              "https://learn.chatgpt.com/docs/extend/mcp?surface=cli", toml=True,
                              register="codex mcp add fullseye -- fullseye-mcp", check="codex mcp list")
CLIENT_NAMES = ("generic", *MCP_CLIENTS)


def _toml_basic_string(text: str) -> str:
    """ASCII だけの TOML の基本文字列 / A TOML basic string written in ASCII only.

    ``"`` と ``\\`` はエスケープし、ASCII の表示できる字の外は ``\\uXXXX`` か ``\\UXXXXXXXX`` で書く
    (TOML はサロゲートの組を受けないので、BMP の外は 8 桁の形)。
    """
    out = []
    for char in text:
        code = ord(char)
        if char in '"\\':
            out.append("\\" + char)
        elif 0x20 <= code < 0x7F:
            out.append(char)
        else:
            out.append(f"\\u{code:04X}" if code <= 0xFFFF else f"\\U{code:08X}")
    return '"' + "".join(out) + '"'


def toml_entry(command: str, args: list[str]) -> str:
    """Codex CLI の ``config.toml`` に貼る表 / The table to paste into Codex CLI's ``config.toml``.

    単一引用符のリテラル文字列は Windows のパスをそのまま書ける。単一引用符・制御文字・ASCII の外の字を
    含む時だけ、エスケープつきの基本文字列にする。出力は ASCII だけなので、日本語 Windows のパイプや
    リダイレクト(cp932)で受けても、日本語の名前のフォルダのパスが元に戻る。
    """
    plain = command.isascii() and command.isprintable() and "'" not in command
    quoted = f"'{command}'" if plain else _toml_basic_string(command)
    return f"[mcp_servers.fullseye]\ncommand = {quoted}\nargs = {json.dumps(args)}\n"


def _client_instructions(lang: str) -> str:
    """確認済みの設定先と出典を表示する / Show verified configuration locations and sources."""
    labels = Text("register: `{}` | check: `{}` | or edit ", "登録: `{}` | 確認: `{}` | 手で書くなら ").in_lang(lang)
    rows = [f"- {client.name} | {labels.format(client.register, client.check) if client.register else ''}"
            f"`{client.path}` | `{GUIDE} --mcp-config {name}` | "
            f"[{Text('Official docs', '公式文書').in_lang(lang)}]({client.source})"
            for name, client in MCP_CLIENTS.items()]
    rows.append("")
    rows.append(Text(
        "The Claude Code command names the server by absolute path: replace `<absolute path of python>` with "
        "the `command` that the Claude Code row's `--mcp-config` command prints, or run `fullseye setup`, which registers "
        "it in this form. The other registration commands start `fullseye-mcp` through the client's PATH, so run them "
        "in the environment where Fullseye is installed, then run the check command. If the client cannot "
        "start the server, edit the file instead: the `--mcp-config` output starts this Python by its "
        "absolute path as `python -P -m fullseye.mcp`. Keep `-P` whenever Python starts the server: the "
        "client starts it in the project folder, and without `-P` Python imports a `fullseye` folder found "
        "there before the installed package. Add only the `fullseye` entry and keep the other entries of an "
        "existing file. "
        "For Claude Code, `--scope user` saves to `~/.claude.json` for your own projects, and Cursor also reads "
        "`~/.cursor/mcp.json` for all your projects. `.mcp.json` and `.cursor/mcp.json` are "
        "shared with everyone who clones the repository, so do not commit this machine's absolute path there. "
        "Paths that start with `.` (`.mcp.json`, `.cursor/mcp.json`) are relative to the root of the project you "
        "open in the client, and paths that start with `~` are in your home folder. Claude Code and Qwen Code read "
        "`.mcp.json` when a session starts and ask you to approve a server from a project file: after saving it, "
        "start a new session in that project and approve `fullseye` when asked. From the shell, Qwen Code takes "
        "`qwen mcp approve fullseye`, followed by a new session.",
        "Claude Code のコマンドはサーバーを絶対パスで指定します。`<absolute path of python>` を "
        "Claude Code の行の `--mcp-config` のコマンドが表示する `command` に置き換えるか、この形で登録する "
        "`fullseye setup` を実行します。他の登録のコマンドは、クライアントの PATH から `fullseye-mcp` を起動します。Fullseye を入れた環境で"
        "実行し、続けて確認のコマンドを打ちます。クライアントがサーバーを起動できない時は、ファイルを手で書きます。"
        "`--mcp-config` の出力は、この Python を絶対パスで `python -P -m fullseye.mcp` の形で起動します。"
        "Python でサーバーを起動する時は `-P` を外しません。クライアントはサーバーをプロジェクトのフォルダで起動し、"
        "`-P` が無いと Python はそこにある `fullseye` フォルダを、入れたパッケージより先に読みます。"
        "足すのは `fullseye` の項目だけで、既にある"
        "ファイルの他の項目は残します。Claude Code の `--scope user` は `~/.claude.json` に保存され、自分の全"
        "プロジェクトで使えます。Cursor も自分の全プロジェクト用に `~/.cursor/mcp.json` を読みます。"
        "`.mcp.json` と `.cursor/mcp.json` はリポジトリを clone した全員が共有するので、この機械の絶対パスを"
        "そこに commit しません。`.` で始まるパス(`.mcp.json`、`.cursor/mcp.json`)は、クライアントで開く"
        "プロジェクトのルートからのパスで、`~` で始まるパスはホームのフォルダです。Claude Code と Qwen Code は"
        " `.mcp.json` をセッションの開始時に読み、プロジェクトのファイルにあるサーバーの承認を求めます。保存したら、"
        "そのプロジェクトで新しいセッションを始め、聞かれたら `fullseye` を承認します。Qwen Code はシェルから "
        "`qwen mcp approve fullseye` でも承認でき、その後に新しいセッションを始めます。",
    ).in_lang(lang))
    codex = Text(
        "The Codex CLI command prints the `[mcp_servers.fullseye]` table as TOML. The other commands print JSON.",
        "Codex CLI のコマンドは `[mcp_servers.fullseye]` の表を TOML で表示します。他のコマンドは JSON を表示します。",
    )
    verified = Text("Official configuration references checked", "公式の設定資料を確認した日").in_lang(lang)
    return f"{verified} {MCP_VERIFIED}\n\n" + "\n".join(rows) + "\n\n" + codex.in_lang(lang)


# サーバーが根として読む環境変数(fullseye/mcp/handles.py の default_roots)。
# The environment variable the server reads for extra roots.
MCP_ROOT_ENV = "FULLSEYE_MCP_ROOT"
FILE_ACCESS = (
    Text(
        "**Let the server read your own files.** By default the server reads only the bundled samples. "
        f"`{MCP_ROOT_ENV}` is an environment variable of the server process. It lists the folders the server "
        "may read. Separate several folders with `;` on Windows and `:` elsewhere. The server reads it once "
        "at startup, and a client may start the server without your shell's variables. Add it to the `env` "
        "of the `fullseye` server entry in the client's configuration, then restart the server or start a "
        "new client session. JSON example (in Codex CLI's TOML, use the same name in the `env` key of "
        "`[mcp_servers.fullseye]`):",
        "**サーバーに手元のファイルを読ませる。** 既定で読めるのは同梱サンプルだけです。"
        f"`{MCP_ROOT_ENV}` はサーバーのプロセスの環境変数で、読んでよいフォルダを並べます。"
        "複数のフォルダは Windows では `;`、それ以外では `:` で区切ります。サーバーは起動時に 1 回だけ読み、"
        "クライアントはシェルの環境変数を渡さずにサーバーを起動することがあります。クライアントの設定の "
        "`fullseye` の項目の `env` に書き、サーバーを起動し直すか、新しいセッションを始めます。"
        "JSON の例(Codex CLI の TOML では `[mcp_servers.fullseye]` の `env` に同じ名前で書きます):",
    ),
    Text(
        "After that, `fullseye_list_samples` also lists the files in those folders, and `fullseye_load_image` "
        f"accepts their names and paths. If a path is refused as outside the readable folders, its folder is not in "
        f"`{MCP_ROOT_ENV}`. If the reply lists the readable extensions, the folder is readable but the server "
        "does not read that file type: save the image in one of those formats. If a file "
        "is reported missing, the reply lists readable names, nearest first: if the file you meant is in that "
        f"list, correct the name; if it is not, check that its folder is in `{MCP_ROOT_ENV}`.",
        "これで `fullseye_list_samples` にそのフォルダのファイルも並び、`fullseye_load_image` がその名前とパスを"
        f"受けます。パスが根の外として断られた時は、そのフォルダが `{MCP_ROOT_ENV}` に入っていません。"
        "読める拡張子が返った時は、フォルダは読める場所にあり、サーバーがその種類のファイルを読みません。"
        "画像をその中の形式で保存し直します。ファイルが無いと"
        "返った時は、読める名前が近い順に並びます。目当てのファイルが一覧にあれば名前を直し、無ければそのフォルダが "
        f"`{MCP_ROOT_ENV}` に入っているかを確かめます。",
    ),
)


def _file_access(lang: str) -> str:
    """手元のファイルを読ませる設定の例 / Show how to add a readable folder to the server entry."""
    example = json.dumps({"env": {MCP_ROOT_ENV: "C:\\path\\to\\images"}}, indent=2)
    before, after = (text.in_lang(lang) for text in FILE_ACCESS)
    return f"{before}\n\n```json\n{example}\n```\n\n{after}"


AGENT_WORKFLOW = Text(
    """- **Search and check.** Fullseye has thousands of operators and no tool lists them all, so search before deciding one is absent. Call `fullseye_find_ops` with a `query` that describes the task in words (Japanese and other languages work), or `fullseye_plan` instead when the input and goal data kinds are known. Then read the contracts with `fullseye_op_cards` for a shortlist, or `fullseye_describe` with `kind="op"` and the operator's `name` for one operator. Expect candidates and a contract with data kinds and parameters. `fullseye_search_ops` matches only part of an English name. If a query misses, rephrase it, use English, raise `limit`, or try the exact name. A row with `executable` false does not run through MCP. Check availability in the active environment before choosing it.
- **Execute and inspect.** Call `fullseye_load_image` with a local `path`. Request `data_kind` alongside the `handle` by setting `params._meta` to `{"fullseye/dataKindKeys": true}`. Check the `stages` list with `fullseye_validate_pipeline` and pass the input data kind as `start_kind` (for example `"image"`). Then pass the `handle` and the same `stages` to `fullseye_pipeline`. Expect an output handle and stage diagnostics. If a call fails or a stage degrades, inspect the reported reason and fix the inputs, data kinds or backend before accepting the result.
- **Show the picture.** The person sees only what you show; a handle or a saved file is not on the screen. Pass `show=true` to `fullseye_load_image`, `fullseye_apply` or `fullseye_pipeline`, or call `fullseye_show` with the `handle`. For an image file that you have written yourself, also with cv2 or matplotlib, run `fullseye show out.png` in the shell; in Python call `fullseye.show(img)`. The next picture replaces the one in the window. For two side by side pass `window="before"` with `place="left"` and `window="after"` with `place="right"`. `fullseye_windows` lists, moves, arranges, zooms, saves and closes the windows; they close by themselves when the conversation ends.
- **Save the result.** To save an output image, run the same stages with the CLI: `fullseye pipeline image.png result.png --ops gaussian,sobel_mag` writes `result.png`. With MCP, `fullseye_export_json` with the output `handle` returns a small result (measurements, a region, a short table) as JSON in `structuredContent` for the client to save. A full-size image is usually larger than its response limit and is refused: keep the handle for inspection in the current session and save the image through the CLI.
- **Respect the sandbox.** Use the bundled samples, or local files the user authorized in the folders listed in the server's `FULLSEYE_MCP_ROOT` environment variable. The user decides which folders are listed. When file access is refused, do not change the server entry or its `env` yourself: tell the user which path was refused and ask the user whether to add its folder. Only the user adds a folder as shown above and restarts the server. Do not add a folder to reach the target of a link that points outside the listed folders. Operators must use local inputs and must never call the network or open a browser. Fetch authorized data in the host before passing local input to an operator.""",
    """- **探して確認する。** 演算子は数千あり、全部を並べるツールは無いので、無いと判断する前に探します。`fullseye_find_ops` にやりたい事を言葉で書いた `query` を渡します(日本語なども可)。入力と目標のデータ種が分かっている時は、代わりに `fullseye_plan` を使えます。次に、絞った候補の契約を `fullseye_op_cards` で読みます(1 つの演算子なら `fullseye_describe` に `kind="op"` と演算子名 `name` を渡します)。候補と、データ種・引数の契約を確認します。`fullseye_search_ops` は英語の名前の一部だけを照合します。見つからない時は、言い換える・英語にする・`limit` を上げる・正確な名前で探す、を試します。`executable` が偽の行は MCP では走りません。利用中の環境で実行できるか確認します。
- **実行して点検する。** `fullseye_load_image` にローカルの `path` を渡します。`params._meta` に `{"fullseye/dataKindKeys": true}` を指定すると、`handle` と画像のデータ種 `data_kind` を取得できます。`fullseye_validate_pipeline` に `stages` と入力データ種 `start_kind` を渡して検査します(例: `"image"`)。次に `handle` と同じ `stages` を `fullseye_pipeline` に渡します。出力ハンドルと段ごとの診断が返ります。失敗や劣化が報告された時は原因を確認し、入力・データ種・バックエンドを直してから結果を採用します。
- **絵を見せる。** 人に見えるのは、見せた絵だけです。ハンドルや保存したファイルは、そのままでは画面に出ません。`fullseye_load_image`・`fullseye_apply`・`fullseye_pipeline` に `show=true` を渡すか、`fullseye_show` に `handle` を渡します。自分で書いた画像ファイル(cv2 や matplotlib で書いた物も)は、シェルで `fullseye show out.png` を走らせます。Python なら `fullseye.show(img)` です。次の絵は同じ窓で入れ替わります。2 枚を並べる時は、`window="before"` と `place="left"`、`window="after"` と `place="right"` を渡します。窓の一覧・移動・整列・拡大・保存・閉じるは `fullseye_windows` です。窓は会話が終わると自分で閉じます。
- **結果を保存する。** 出力画像を保存する時は、同じ段を CLI で走らせます。`fullseye pipeline image.png result.png --ops gaussian,sobel_mag` で `result.png` に書かれます。MCP の `fullseye_export_json` に出力の `handle` を渡すと、小さい結果(測定値・領域・短い表)が `structuredContent` の JSON で返り、クライアント側で保存できます。原寸の画像はたいてい応答の上限を超えて断られます。今のセッションでハンドルを使って点検し、画像は CLI で保存します。
- **サンドボックスを守る。** 同梱サンプル、またはサーバーの環境変数 `FULLSEYE_MCP_ROOT` に並べたフォルダの中で利用者が許可したファイルを使います。どのフォルダを並べるかは利用者が決めます。アクセスが拒否された時は、サーバーの項目やその `env` を自分で変えません。断られたパスを伝え、そのフォルダを足すかを利用者に尋ねます。フォルダを足すのは利用者で、上の例のとおりに書いてサーバーを起動し直します。並べたフォルダの外を指すリンクの先を読むために、フォルダを足しません。op の中からネットワークやブラウザを呼んではいけません。必要なデータはホスト側で許可を得て取得し、ローカル入力として op に渡します。""",
)
LINKS = Text(
    "- [Operator catalog](https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/fullseye/OP_CATALOG.en.md)",
    "- [演算子カタログ](https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/fullseye/OP_CATALOG.md)",
)


def _width(text: str) -> int:
    """端末での表示の幅(全角は 2 桁) / Display width in a terminal (wide characters take two cells)."""
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def welcome(lang: str) -> str:
    """入口だけを短く表示 / Show the entry points in a compact form.

    見出しはコロンで終わり、コマンドは全部の行で同じ桁から始まる。同じ行の ``  |  `` は、その用途の
    コマンドが 2 つあること。Studio の代わりの起動は次の行に分けて書く。
    """
    choices = (
        (Text("Studio", "Studio"), STUDIO.commands[:1]),
        (Text("  If that fails", "  使えない時"), STUDIO.commands[1:]),
        (Text("Find operators", "演算子を探す"), ("fullseye ops --search <term>", "fullseye has <op>")),
        (Text("Show a picture", "画像を表示する"), ("fullseye show image.png",)),
        (Text("AI agents", "AI エージェント"), ("fullseye-mcp", AGENT_GUIDE)),
        (RAG.title, (RAG.commands[0],)),
        (DOCTOR.title, (DOCTOR.commands[0],)),
        (Text("Full guide", "全体の案内"), (GUIDE,)),
        (Text("Optional setup", "オプションのセットアップ"), (SETUP,)),
    )
    rows = [(f"{title.in_lang(lang)}:", "  |  ".join(commands)) for title, commands in choices]
    column = max(_width(title) for title, _ in rows) + 2
    return "\n".join([DESCRIPTION.in_lang(lang), "",
                      *(title + " " * (column - _width(title)) + commands for title, commands in rows)])


def guide(lang: str, *, for_llm: bool = False) -> str:
    """共通の手順を Markdown にする / Render the shared steps as Markdown."""
    parts = ["# Fullseye", "> " + DESCRIPTION.in_lang(lang)]
    heading = "###" if for_llm else "##"
    labels = (("Commands", "Expected", "If it differs") if lang == "en"
              else ("打つコマンド", "期待する出力", "違った時の対処"))
    for step in STEPS:
        commands = "\n".join(step.commands)
        text = f"\n\n**{labels[0]}**" if for_llm else ""
        text += f"\n\n```sh\n{commands}\n```\n\n"
        expected, recovery = step.expected.in_lang(lang), step.recovery.in_lang(lang)
        text += (f"**{labels[1]}**  {expected}\n\n**{labels[2]}**  {recovery}"
                 if for_llm else f"{expected}\n\n{recovery}")
        if step is MCP:
            text += "\n\n" + _client_instructions(lang) + "\n\n" + _file_access(lang)
        parts.append(f"{heading} {step.title.in_lang(lang)}{text}")
    if for_llm:
        from .mcp.server import handle_tools_list

        tools = handle_tools_list({"profile": "full"})["tools"]
        parts.extend([
            Text("### MCP workflow", "### MCP の手順").in_lang(lang) + "\n\n" + AGENT_WORKFLOW.in_lang(lang),
            Text("### MCP tools", "### MCP ツール").in_lang(lang) + "\n\n"
            + "\n".join(f"- `{tool['name']}`" for tool in tools),
            Text("## Documentation", "## 文書").in_lang(lang) + "\n\n" + LINKS.in_lang(lang),
        ])
    return "\n\n".join(parts) + "\n"


def readme_section() -> str:
    """README の冒頭用に手順を抜粋 / Select the first steps for the README."""
    return "\n".join([
        "## First 5 minutes",
        "",
        "```sh",
        INSTALL.commands[0],
        STUDIO.commands[0],
        "```",
        "",
        STUDIO.expected.en,
        f"Use `{STUDIO.commands[1]}` if the Studio launcher is missing.",
        "",
        "- Show a picture in a window with `fullseye show image.png`, from a script with `fullseye.show(img)`, from an AI "
        "agent over MCP with `fullseye_show`.",
        f"- Find operators with `{SEARCH.commands[0]}` and `{SEARCH.commands[1]}`.",
        f"- Find operators by describing the task in words, in English or Japanese, with `{RAG.commands[0]}`.",
        f"- Read `{GUIDE}` for pipeline, MCP and troubleshooting steps.",
        f"- Give an AI agent `{AGENT_GUIDE}` or "
        "[llms.txt](https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/fullseye/llms.txt).",
    ]) + "\n"


def add_arguments(parser) -> None:
    """guide の引数を定義する / Define the guide's arguments."""
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--for-llm", action="store_true", help="print the agent guide as Markdown")
    modes.add_argument("--mcp-config", choices=CLIENT_NAMES, metavar="CLIENT",
                       help="print MCP stdio configuration as JSON, or TOML for codex (choices: %(choices)s)")
    parser.add_argument("--lang", choices=("ja", "en"), help="override the guide language")


def emit(value: str) -> None:
    """案内を標準出力へ出す / Write a guide page to stdout.

    案内(引数なしの ``fullseye``・``fullseye guide``・``--for-llm``)と Codex CLI の TOML は、他のコマンドと
    同じく標準出力の符号化のまま出す。日本語 Windows のパイプやリダイレクトは cp932 で、ここだけ UTF-8 に
    付け替えると ``fullseye guide > guide.md``・``guide --for-llm > llm.md``・``| more`` が文字化けする。
    エージェントの側(Claude Code・Qwen Code)は UTF-8 と cp932 のどちらも読む。英語の案内と TOML は ASCII だけ。

    Guide pages and the TOML configuration keep the stream's own encoding, like every
    other command. The English guide and the TOML are ASCII only.
    """
    print(value, end="")


def show(args) -> int:
    """guide の選択された表示を標準出力へ / Print the selected guide output."""
    if args.mcp_config:
        from pathlib import Path

        from . import _require_installed_package_for_mcp

        try:
            _require_installed_package_for_mcp()
        except RuntimeError as exc:
            print("MCP config notice: " + str(exc).splitlines()[0], file=sys.stderr, flush=True)
        entry = {"command": str(Path(sys.executable).absolute()), "args": ["-P", "-m", "fullseye.mcp"]}
        client = MCP_CLIENTS.get(args.mcp_config)
        if client and client.toml:
            # ASCII だけの TOML / The TOML is ASCII only, so any code page reads it.
            emit(toml_entry(**entry))
            return 0
        config = {"mcpServers": {"fullseye": {**entry, **(client.settings or {})}}} if client else entry
        print(json.dumps(config, indent=2))
    else:
        from .setup_cmd import detect_lang

        emit(guide(detect_lang(override=args.lang), for_llm=args.for_llm))
    return 0
