# Novel Exporter

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Batch translate novels from English/Japanese to Chinese with optional TTS audio generation.

## Features

- **Web Scraping**: Fetch novels from Literotica.com and Pixiv.net
- **Tag Discovery**: Browse and fetch popular novels by Pixiv tags
- **AI Translation**: High-quality translation via OpenRouter API (Grok, Qwen, Claude)
- **Batch Processing**: Process multiple novels from URL lists
- **TTS Audio**: Generate Chinese audio using Alibaba Qwen TTS (13 voice options)
- **Smart Organization**: Automatic file management with `input/` and `output/` directories

## Quick Start

```bash
# Clone the repository
git clone https://github.com/frankhanhjalt/novel-exporter.git
cd novel-exporter

# Install
pip install -e .

# Configure (copy and edit with your API keys)
cp .env.example .env

# Translate a novel
novel-exporter translate https://www.pixiv.net/novel/show.php?id=12345
```

## Installation

### Using pip

```bash
pip install -e .
```

### Using uv (recommended)

```bash
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -e .
```

### Development Setup

```bash
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and configure your API keys:

```bash
cp .env.example .env
```

### Required Settings

| Variable | Description | Get it from |
|----------|-------------|-------------|
| `NOVEL_OPENROUTER_API_KEY` | OpenRouter API key for translation | [openrouter.ai/keys](https://openrouter.ai/keys) |

### Optional Settings

| Variable | Description | Default |
|----------|-------------|---------|
| `NOVEL_DASHSCOPE_API_KEY` | Alibaba DashScope key for TTS | - |
| `NOVEL_TRANSLATION_MODEL` | Translation model | `x-ai/grok-4.1-fast` |
| `NOVEL_TTS_VOICE` | Default TTS voice | `Cherry` |
| `PIXIV_SESSION` | Pixiv PHPSESSID for authenticated access | - |

## Usage

### Discover Novels by Tag

Fetch popular novels from a Pixiv tag:

```bash
# Fetch top 20 novels from a tag
novel-exporter fetch-tag ファンタジー

# Fetch specific number
novel-exporter fetch-tag 恋愛 -n 10

# Different sort order (popular_d, date_d, etc.)
novel-exporter fetch-tag 異世界 --order popular_d
```

URLs are saved to `url/<tag>.txt`.

### Translate Novels

```bash
# From a single URL
novel-exporter translate https://www.pixiv.net/novel/show.php?id=12345

# From a URL list file
novel-exporter translate url/ファンタジー.txt

# From a local text file
novel-exporter translate novel.txt

# With TTS audio generation
novel-exporter translate URL --audio

# Using a specific model
NOVEL_TRANSLATION_MODEL="qwen/qwen3-235b-a22b-2507" novel-exporter translate URL
```

### Batch Translate Input Folder

Translate all files in the `input/` directory:

```bash
novel-exporter translate-input
```

### Preview Content (Parse Only)

```bash
novel-exporter parse URL              # Preview first chapter
novel-exporter parse URL --full       # Full content
novel-exporter parse URL --chapter 3  # Specific chapter
novel-exporter parse URL --save output.txt
```

### TTS Commands

```bash
novel-exporter list-voices              # Show available voices
novel-exporter test-tts "测试文本" -v Cherry -o test.wav
```

### View Configuration

```bash
novel-exporter config
```

## Output Structure

```
novel-exporter/
├── url/                    # URL lists from fetch-tag
│   └── ファンタジー.txt
├── input/                  # Raw scraped content (original language)
│   └── original_title.txt
└── output/                 # Translated novels
    └── translated_title/
        ├── translated_title.txt
        └── translated_title.wav  # (if --audio)
```

## Supported Models

| Model | Provider | Notes |
|-------|----------|-------|
| `x-ai/grok-4.1-fast` | xAI | Default, fast and reliable |
| `x-ai/grok-3-fast` | xAI | Alternative |
| `qwen/qwen3-235b-a22b-2507` | Alibaba | Good for Chinese |
| `anthropic/claude-3.5-sonnet` | Anthropic | High quality |

See [OpenRouter Models](https://openrouter.ai/models) for more options.

## Pixiv Authentication

For authenticated access (required for some content):

1. Log into [Pixiv](https://www.pixiv.net) in your browser
2. Open DevTools (F12) → Application → Cookies
3. Copy the `PHPSESSID` value
4. Add to `.env`: `PIXIV_SESSION=your-phpsessid-value`

## Example Workflow

```bash
# 1. Discover novels by tag
novel-exporter fetch-tag ファンタジー -n 20

# 2. Review the URL list
cat url/ファンタジー.txt

# 3. Translate all discovered novels
novel-exporter translate url/ファンタジー.txt

# 4. Or translate with audio
novel-exporter translate url/ファンタジー.txt --audio
```

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
