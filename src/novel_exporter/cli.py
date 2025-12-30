"""Command-line interface for Novel Exporter."""

import asyncio
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from .config import settings
from .core.pipeline import PipelineConfig, TranslationPipeline
from .core.translator import TranslationConfig
from .tts.qwen_tts import TTSConfig, list_available_voices


console = Console()


@click.group()
@click.version_option(version="1.0.0")
def main():
    """Novel Exporter - Batch translate novels with TTS generation.

    Translate novels from English/Japanese to Chinese with creative adaptation.
    Generates both reading format and TTS-optimized format with audio.
    """
    pass


@main.command()
@click.argument('sources', nargs=-1, required=True)
@click.option('--output', '-o', type=click.Path(), default=None,
              help='Output directory (default: <project>/output)')
@click.option('--voice', '-v', default='Cherry', help='TTS voice (use --list-voices to see options)')
@click.option('--audio', is_flag=True, help='Generate TTS audio')
@click.option('--pixiv-session', envvar='PIXIV_SESSION', help='Pixiv PHPSESSID for authentication')
def translate(sources, output, voice, audio, pixiv_session):
    """Translate novels from URLs or files.

    SOURCES can be URLs (literotica.com, pixiv.net) or local .txt files.

    Examples:

        novel-exporter translate https://www.literotica.com/s/story-name

        novel-exporter translate novel1.txt novel2.txt

        novel-exporter translate urls.txt  # File with one URL per line
    """
    # Validate API keys
    errors = settings.validate_api_keys()
    if errors:
        for error in errors:
            console.print(f"[red]Error:[/red] {error}")
        console.print("\nSet required environment variables:")
        console.print("  export NOVEL_OPENROUTER_API_KEY=your-key")
        console.print("  export NOVEL_DASHSCOPE_API_KEY=your-key")
        raise click.Abort()

    # Validate voice
    if voice not in list_available_voices():
        console.print(f"[yellow]Warning:[/yellow] Voice '{voice}' may not be available")

    # Build configuration
    translation_config = TranslationConfig()
    tts_config = TTSConfig(voice=voice)

    # Use settings default if no output specified
    output_path = Path(output) if output else settings.output_dir

    pipeline_config = PipelineConfig(
        output_dir=output_path,
        translation_config=translation_config,
        tts_config=tts_config,
        generate_audio=audio,
        pixiv_session=pixiv_session,
    )

    # Determine sources
    source_list = []
    for source in sources:
        if Path(source).exists() and Path(source).suffix == '.txt':
            # Could be a file of URLs or a novel file
            with open(source) as f:
                first_line = f.readline().strip()
                if first_line.startswith(('http://', 'https://')):
                    # File of URLs
                    f.seek(0)
                    source_list.extend([
                        line.strip() for line in f
                        if line.strip() and not line.startswith('#')
                    ])
                else:
                    # Novel file
                    source_list.append(source)
        else:
            source_list.append(source)

    console.print(f"\n[bold]Novel Exporter[/bold]")
    console.print(f"Sources: {len(source_list)}")
    console.print(f"Output: {output_path}")
    console.print(f"Voice: {voice}")
    console.print(f"Audio: {'Yes' if audio else 'No'}")
    console.print()

    # Run pipeline
    pipeline = TranslationPipeline(pipeline_config)
    results = asyncio.run(pipeline.process_batch(source_list))

    # Summary
    console.print("\n[bold]Summary[/bold]")
    table = Table()
    table.add_column("Title")
    table.add_column("Chapters")
    table.add_column("Status")

    for result in results:
        status = "[green]OK[/green]" if not result.errors else f"[red]{len(result.errors)} errors[/red]"
        table.add_row(result.novel_title or "Unknown", str(result.chapters_processed), status)

    console.print(table)


@main.command()
@click.argument('source')
@click.option('--pixiv-session', envvar='PIXIV_SESSION', help='Pixiv PHPSESSID')
@click.option('--full', is_flag=True, help='Show full content of first chapter')
@click.option('--save', '-s', type=click.Path(), help='Save parsed content to file')
@click.option('--chapter', '-c', type=int, help='Show specific chapter number')
def parse(source, pixiv_session, full, save, chapter):
    """Parse and display novel content without translating.

    Useful for verifying URL/file parsing before full processing.

    SOURCE can be a URL (literotica.com, pixiv.net) or local .txt file.

    Examples:

        novel-exporter parse https://www.literotica.com/s/story-name

        novel-exporter parse novel.txt --full

        novel-exporter parse URL --save parsed.txt
    """
    from pathlib import Path
    from .parsers.url_parser import URLParser
    from .parsers.txt_parser import TxtParser

    console.print(f"[blue]Parsing:[/blue] {source}")

    # Determine parser
    if source.startswith(('http://', 'https://')):
        parser = URLParser(pixiv_session=pixiv_session)
        if not parser.can_parse(source):
            console.print(f"[red]Error:[/red] Unsupported URL: {source}")
            console.print("Supported: literotica.com, pixiv.net")
            raise click.Abort()
        novel = asyncio.run(parser.parse_async(source))
    else:
        file_path = Path(source)
        if not file_path.exists():
            console.print(f"[red]Error:[/red] File not found: {source}")
            raise click.Abort()
        txt_parser = TxtParser()
        novel = txt_parser.parse(file_path)

    # Display info
    console.print(f"\n[bold green]Successfully parsed![/bold green]")
    console.print(f"\n[bold]Title:[/bold] {novel.title}")
    console.print(f"[bold]Author:[/bold] {novel.author}")
    console.print(f"[bold]Language:[/bold] {novel.language}")
    console.print(f"[bold]Chapters:[/bold] {len(novel.chapters)}")
    console.print(f"[bold]Total Words:[/bold] {novel.total_words:,}")

    if novel.metadata:
        console.print(f"\n[bold]Metadata:[/bold]")
        for key, value in novel.metadata.items():
            if not isinstance(value, (list, dict)):
                console.print(f"  {key}: {value}")

    # Show chapters
    console.print(f"\n[bold]Chapters:[/bold]")

    if chapter:
        # Show specific chapter
        ch = novel.get_chapter(chapter)
        if ch:
            console.print(f"\n[bold]Chapter {ch.number}: {ch.title}[/bold]")
            console.print(f"Words: {ch.word_count:,}")
            console.print("\n" + "-" * 50 + "\n")
            console.print(ch.content if full else ch.content[:2000] + "...")
        else:
            console.print(f"[red]Chapter {chapter} not found[/red]")
    else:
        # Show chapter list with previews
        for ch in novel.chapters[:15]:
            preview = ch.content[:100].replace('\n', ' ')
            console.print(f"  {ch.number}. {ch.title} ({ch.word_count:,} words)")
            if full and ch.number == 1:
                console.print(f"\n[dim]First chapter content:[/dim]")
                console.print(ch.content[:3000])
                if len(ch.content) > 3000:
                    console.print(f"... ({len(ch.content) - 3000} more characters)")
            else:
                console.print(f"     [dim]{preview}...[/dim]")

        if len(novel.chapters) > 15:
            console.print(f"\n  ... and {len(novel.chapters) - 15} more chapters")

    # Save to file if requested
    if save:
        save_path = Path(save)
        with open(save_path, 'w', encoding='utf-8') as f:
            f.write(f"Title: {novel.title}\n")
            f.write(f"Author: {novel.author}\n")
            f.write(f"Language: {novel.language}\n")
            f.write(f"Chapters: {len(novel.chapters)}\n")
            f.write(f"Words: {novel.total_words}\n")
            f.write("\n" + "=" * 50 + "\n\n")

            for ch in novel.chapters:
                f.write(f"Chapter {ch.number}: {ch.title}\n")
                f.write("-" * 30 + "\n")
                f.write(ch.content)
                f.write("\n\n" + "=" * 50 + "\n\n")

        console.print(f"\n[green]Saved to:[/green] {save_path}")


@main.command('list-voices')
def list_voices():
    """List available TTS voices."""
    voices = list_available_voices()

    console.print("\n[bold]Available Voices[/bold]\n")

    table = Table()
    table.add_column("Voice")
    table.add_column("Type")

    voice_types = {
        'Cherry': 'Female - Standard',
        'Serena': 'Female - Standard',
        'Jennifer': 'Female - Standard',
        'Katerina': 'Female - Standard',
        'Ryan': 'Male - Standard',
        'Elias': 'Male - Standard',
        'Ethan': 'Male - Standard',
        'Jada': 'Female - Shanghai Dialect',
        'Dylan': 'Male - Beijing Dialect',
        'Sunny': 'Female - Sichuan Dialect',
        'Rocky': 'Male - Cantonese',
        'Lily': 'Female - Northeastern',
        'Luna': 'Female - Taiwanese',
    }

    for voice in voices:
        voice_type = voice_types.get(voice, 'Unknown')
        table.add_row(voice, voice_type)

    console.print(table)


@main.command()
@click.argument('text')
@click.option('--voice', '-v', default='Cherry', help='TTS voice')
@click.option('--output', '-o', type=click.Path(), default='test_audio.wav',
              help='Output audio file')
def test_tts(text, voice, output):
    """Test TTS with a short text sample.

    Example:
        novel-exporter test-tts "你好，这是一个测试。" -v Cherry -o test.wav
    """
    if not settings.dashscope_api_key:
        console.print("[red]Error:[/red] NOVEL_DASHSCOPE_API_KEY not set")
        raise click.Abort()

    from .tts.qwen_tts import QwenTTS, TTSConfig

    config = TTSConfig(voice=voice)
    tts = QwenTTS(config=config)

    console.print(f"[blue]Generating audio...[/blue]")
    console.print(f"  Text: {text[:50]}...")
    console.print(f"  Voice: {voice}")

    async def generate():
        result = await tts.generate_speech(text)
        if result.audio_url:
            audio_data = await tts.download_audio(result.audio_url)
            with open(output, 'wb') as f:
                f.write(audio_data)
            return True
        return False

    success = asyncio.run(generate())

    if success:
        console.print(f"[green]Saved:[/green] {output}")
    else:
        console.print("[red]Failed to generate audio[/red]")


@main.command()
def config():
    """Show current configuration."""
    console.print("\n[bold]Current Configuration[/bold]\n")

    table = Table()
    table.add_column("Setting")
    table.add_column("Value")

    table.add_row("OpenRouter API Key", "***" if settings.openrouter_api_key else "[red]Not set[/red]")
    table.add_row("Translation Model", settings.translation_model)
    table.add_row("DashScope API Key", "***" if settings.dashscope_api_key else "[red]Not set[/red]")
    table.add_row("TTS Model", settings.tts_model)
    table.add_row("TTS Voice", settings.tts_voice)
    table.add_row("Output Dir", str(settings.output_dir))
    table.add_row("Batch Size", str(settings.batch_size))

    console.print(table)

    console.print("\n[bold]Environment Variables:[/bold]")
    console.print("  NOVEL_OPENROUTER_API_KEY - OpenRouter API key")
    console.print("  NOVEL_DASHSCOPE_API_KEY  - Alibaba DashScope API key")
    console.print("  PIXIV_SESSION            - Pixiv PHPSESSID cookie")


@main.command('fetch-tag')
@click.argument('tag')
@click.option('--count', '-n', default=20, help='Number of novels to fetch')
@click.option('--order', '-o', default='popular_male_d',
              type=click.Choice(['popular_male_d', 'popular_d', 'date_d']),
              help='Sort order')
@click.option('--pixiv-session', envvar='PIXIV_SESSION', help='Pixiv PHPSESSID')
def fetch_tag(tag, count, order, pixiv_session):
    """Fetch popular novels from a Pixiv tag.

    Saves novel URLs to a file in the input directory for batch translation.

    TAG is the Pixiv tag to search (e.g., "催眠", "洗脳", "淫魔").

    Examples:

        novel-exporter fetch-tag 催眠 -n 10

        novel-exporter fetch-tag 洗脳 --order popular_d
    """
    from .parsers.pixiv_scraper import PixivScraper
    import os

    # Try to load from .env if not set
    if not pixiv_session:
        from dotenv import load_dotenv
        load_dotenv()
        pixiv_session = os.getenv('PIXIV_SESSION')

    if not pixiv_session:
        console.print("[yellow]Warning:[/yellow] No PIXIV_SESSION set. Some content may be restricted.")

    console.print(f"\n[bold]Fetching novels for tag:[/bold] {tag}")
    console.print(f"Order: {order}, Count: {count}\n")

    scraper = PixivScraper(php_session_id=pixiv_session)

    async def fetch():
        return await scraper.fetch_tag_novels(tag, max_results=count, order=order)

    try:
        novels = asyncio.run(fetch())
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise click.Abort()

    if not novels:
        console.print("[yellow]No novels found[/yellow]")
        return

    # Display results
    table = Table()
    table.add_column("#", width=3)
    table.add_column("Title", max_width=40)
    table.add_column("Author", max_width=15)
    table.add_column("Words")
    table.add_column("Bookmarks")

    for i, novel in enumerate(novels, 1):
        table.add_row(
            str(i),
            novel['title'][:40],
            novel['author'][:15] if novel['author'] else 'Unknown',
            f"{novel['text_count']:,}",
            f"{novel['bookmark_count']:,}",
        )

    console.print(table)

    # Save URLs to url directory
    url_dir = settings.url_dir
    url_dir.mkdir(parents=True, exist_ok=True)

    # Create a safe filename from tag
    import re
    safe_tag = re.sub(r'[<>:"/\\|?*]', '', tag)
    urls_file = url_dir / f"{safe_tag}.txt"

    with open(urls_file, 'w', encoding='utf-8') as f:
        for novel in novels:
            f.write(f"{novel['url']}\n")

    console.print(f"\n[green]Saved {len(novels)} URLs to:[/green] {urls_file}")
    console.print(f"\nTo translate all:\n  novel-exporter translate {urls_file}")


@main.command('fetch')
@click.argument('sources', nargs=-1, required=True)
@click.option('--pixiv-session', envvar='PIXIV_SESSION', help='Pixiv PHPSESSID')
def fetch(sources, pixiv_session):
    """Fetch novels and save raw content to input folder (no translation).

    SOURCES can be URLs or URL list files from fetch-tag.

    Examples:

        novel-exporter fetch url/催眠.txt

        novel-exporter fetch https://www.pixiv.net/novel/show.php?id=12345
    """
    from .parsers.url_parser import URLParser
    from .parsers.txt_parser import TxtParser
    import os

    # Try to load from .env if not set
    if not pixiv_session:
        from dotenv import load_dotenv
        load_dotenv()
        pixiv_session = os.getenv('PIXIV_SESSION')

    # Gather all URLs
    url_list = []
    for source in sources:
        source_path = Path(source)
        if source_path.exists() and source_path.suffix == '.txt':
            with open(source_path) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        url_list.append(line)
        elif source.startswith(('http://', 'https://')):
            url_list.append(source)
        else:
            console.print(f"[yellow]Skipping:[/yellow] {source}")

    if not url_list:
        console.print("[red]No URLs found[/red]")
        raise click.Abort()

    console.print(f"\n[bold]Fetching {len(url_list)} novels[/bold]\n")

    input_dir = settings.input_dir
    input_dir.mkdir(parents=True, exist_ok=True)

    if pixiv_session:
        console.print(f"[green]Using PIXIV_SESSION[/green]")

    parser = URLParser(pixiv_session=pixiv_session)
    success = 0
    failed = 0

    for i, url in enumerate(url_list, 1):
        console.print(f"[{i}/{len(url_list)}] {url[:60]}...")
        try:
            novel = asyncio.run(parser.parse_async(url))

            # Save raw content
            safe_title = novel.title
            for char in '<>:"/\\|?*':
                safe_title = safe_title.replace(char, '')
            # Truncate to ensure filename doesn't exceed filesystem limits
            # ext4 max is 255 bytes, Japanese chars are ~3 bytes each
            while len(safe_title.encode('utf-8')) > 200:
                safe_title = safe_title[:-1]

            output_file = input_dir / f"{safe_title}.txt"

            import re
            with open(output_file, 'w', encoding='utf-8') as f:
                for chapter in novel.chapters:
                    # Remove Pixiv image tags like [pixivimage:12345-1]
                    content = re.sub(r'\[pixivimage:[^\]]+\]', '', chapter.content)
                    # Remove empty lines caused by removed tags
                    content = re.sub(r'\n{3,}', '\n\n', content)
                    f.write(content.strip())
                    f.write("\n\n")

            console.print(f"  [green]OK[/green] {novel.title[:40]}")
            success += 1
        except Exception as e:
            console.print(f"  [red]Error:[/red] {e}")
            failed += 1

    console.print(f"\n[bold]Done:[/bold] {success} success, {failed} failed")
    console.print(f"Saved to: {input_dir}")


@main.command('translate-input')
def translate_input():
    """Translate all .txt files in the input directory.

    Processes all raw text files saved by the parser (not URL lists).

    Example:

        novel-exporter translate-input
    """
    from .core.pipeline import PipelineConfig, TranslationPipeline
    from .core.translator import TranslationConfig
    from .parsers.txt_parser import TxtParser

    input_dir = settings.input_dir
    if not input_dir.exists():
        console.print(f"[red]Error:[/red] Input directory not found: {input_dir}")
        raise click.Abort()

    # Find all txt files (excluding URL list files)
    txt_files = []
    for f in input_dir.glob('*.txt'):
        with open(f, 'r', encoding='utf-8') as file:
            first_line = file.readline().strip()
            # Skip URL list files (start with # or http)
            if not first_line.startswith(('#', 'http://', 'https://')):
                txt_files.append(f)

    if not txt_files:
        console.print("[yellow]No text files found in input directory[/yellow]")
        console.print(f"Looking in: {input_dir}")
        return

    console.print(f"\n[bold]Found {len(txt_files)} text files to translate[/bold]\n")

    for f in txt_files:
        console.print(f"  - {f.name}")

    console.print()

    # Process each file
    translation_config = TranslationConfig()
    pipeline_config = PipelineConfig(
        output_dir=settings.output_dir,
        translation_config=translation_config,
        generate_audio=False,
    )

    pipeline = TranslationPipeline(pipeline_config)
    results = asyncio.run(pipeline.process_batch([str(f) for f in txt_files]))

    # Summary
    console.print("\n[bold]Summary[/bold]")
    table = Table()
    table.add_column("Title")
    table.add_column("Chapters")
    table.add_column("Status")

    for result in results:
        status = "[green]OK[/green]" if not result.errors else f"[red]{len(result.errors)} errors[/red]"
        table.add_row(result.novel_title or "Unknown", str(result.chapters_processed), status)

    console.print(table)


if __name__ == '__main__':
    main()
