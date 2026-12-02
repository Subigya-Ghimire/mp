"""
Ingest the AtelierAI markdown knowledge base into the project's RAG store.

The markdown corpus lives in ``backend/knowledge_base/data`` and uses the format:

    ### KB-001 | Entry title
    category: fundamentals
    level: all
    tags: construction, basic shapes

    Body text for the entry...

Each entry becomes one ``ArtResource`` with a single ``ResourceChunk`` whose
embedding is stored in the database (the same store used by the AI mentor's
``search_knowledge_base`` pipeline).

Usage:
    python manage.py ingest_kb                 # ingest + embed
    python manage.py ingest_kb --no-embed      # ingest text only (fast)
    python manage.py ingest_kb --rebuild       # delete ingested entries first
    python manage.py ingest_kb --dir PATH      # read a different folder
"""
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from knowledge_base.models import ArtResource, ResourceCategory, ResourceChunk

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
KB_GLOB = 'atelierai_kb_*.md'
KNOWN_META = ('category', 'level', 'tags')
VALID_LEVELS = {'beginner', 'intermediate', 'advanced', 'all'}


def parse_kb(path):
    """Parse one markdown file into a list of entry dicts."""
    text = path.read_text(encoding='utf-8')
    entries = []

    for block in re.split(r'^### ', text, flags=re.M)[1:]:
        lines = block.strip().splitlines()
        if not lines:
            continue

        header = lines[0].strip()
        if '|' not in header:
            continue
        kb_id, title = [part.strip() for part in header.split('|', 1)]
        if not kb_id or not title:
            continue

        meta = {}
        body_lines = []
        in_meta = True
        for line in lines[1:]:
            if in_meta:
                if not line.strip():
                    in_meta = False
                    continue
                match = re.match(r'^(category|level|tags):\s*(.*)$', line, flags=re.I)
                if match:
                    meta[match.group(1).lower()] = match.group(2).strip()
                    continue
                in_meta = False
            body_lines.append(line)

        body = '\n'.join(body_lines).strip()
        # Drop a trailing horizontal rule that separates entries.
        body = re.split(r'\n---\s*$', body, maxsplit=1)[0].strip()
        if not body:
            continue

        level = (meta.get('level') or 'all').lower()
        if level not in VALID_LEVELS:
            level = 'all'

        entries.append({
            'id': kb_id,
            'title': title,
            'category': (meta.get('category') or 'general').strip(),
            'level': level,
            'tags': (meta.get('tags') or '').strip(),
            'text': body,
            'source': path.name,
        })

    return entries


def category_name(raw):
    """Turn a metadata category such as ``subjects-animals`` into a label."""
    cleaned = re.sub(r'[-_]+', ' ', raw).strip()
    return cleaned.title() if cleaned else 'General'


def short_description(body, limit=280):
    text = re.sub(r'\s+', ' ', body).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(' ', 1)[0]
    return cut + '…'


class Command(BaseCommand):
    help = 'Ingest the AtelierAI markdown knowledge base into the RAG store.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dir', default=None,
            help='Folder containing atelierai_kb_*.md files '
                 '(default: knowledge_base/data).',
        )
        parser.add_argument(
            '--no-embed', action='store_true',
            help='Store the text without computing embeddings (search will ignore it).',
        )
        parser.add_argument(
            '--rebuild', action='store_true',
            help='Delete previously ingested knowledge-base entries before ingesting.',
        )
        parser.add_argument(
            '--batch-size', type=int, default=32,
            help='Embedding batch size (default: 32).',
        )

    def handle(self, *args, **options):
        data_dir = Path(options['dir']).expanduser() if options['dir'] else DEFAULT_DATA_DIR
        files = sorted(data_dir.glob(KB_GLOB))
        if not files:
            raise CommandError(f'No {KB_GLOB} files found in {data_dir}')

        self.stdout.write(f'\n--- Knowledge base files ({len(files)}) ---')
        entries = []
        seen = set()
        for path in files:
            parsed = parse_kb(path)
            self.stdout.write(f'  {path.name}: {len(parsed)} entries')
            for entry in parsed:
                if entry['id'] in seen:
                    raise CommandError(
                        f"Duplicate entry id {entry['id']} (from {path.name})"
                    )
                seen.add(entry['id'])
                entries.append(entry)

        if not entries:
            raise CommandError('No knowledge-base entries could be parsed.')

        if options['rebuild']:
            with transaction.atomic():
                deleted, _ = ArtResource.objects.filter(kb_id__isnull=False).delete()
            self.stdout.write(self.style.WARNING(f'Removed {deleted} previously ingested rows.'))

        embeddings = None
        if not options['no_embed']:
            self.stdout.write('\n--- Generating embeddings ---')
            embeddings = self._embed_entries(entries, options['batch_size'])
        else:
            self.stdout.write(self.style.WARNING(
                '\nSkipping embeddings (--no-embed). Chunks will not be searchable.'
            ))

        created = updated = chunks = 0
        categories = {}

        with transaction.atomic():
            for index, entry in enumerate(entries):
                raw_category = entry['category']
                category = categories.get(raw_category)
                if category is None:
                    category, _ = ResourceCategory.objects.get_or_create(
                        slug=slugify(raw_category) or 'general',
                        defaults={
                            'name': category_name(raw_category),
                            'description': f'Knowledge base category: {category_name(raw_category)}',
                        },
                    )
                    categories[raw_category] = category

                defaults = {
                    'title': entry['title'],
                    'description': short_description(entry['text']),
                    'content': entry['text'],
                    'category': category,
                    'difficulty_level': entry['level'],
                    'tags': entry['tags'],
                    'source': entry['source'],
                }
                resource, was_created = ArtResource.objects.update_or_create(
                    kb_id=entry['id'],
                    defaults=defaults,
                )
                created += 1 if was_created else 0
                updated += 0 if was_created else 1

                chunk_defaults = {'content': entry['text']}
                if embeddings is not None:
                    chunk_defaults['embedding'] = embeddings[index]

                ResourceChunk.objects.update_or_create(
                    resource=resource,
                    chunk_index=0,
                    defaults=chunk_defaults,
                )
                # KB entries are one chunk each; remove any stale extra chunks.
                resource.chunks.exclude(chunk_index=0).delete()
                chunks += 1

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Ingested {len(entries)} entries '
            f'({created} created, {updated} updated, {chunks} chunks, '
            f'{len(categories)} categories).'
        ))
        if embeddings is not None:
            self.stdout.write(self.style.SUCCESS('Embeddings stored in ResourceChunk.embedding.'))

    # ------------------------------------------------------------------
    def _embed_entries(self, entries, batch_size):
        """Embed title + tags + body for every entry, batching when possible."""
        from mentor.services import generate_embedding, get_embedder

        docs = [f"{e['title']}. {e['tags']}. {e['text']}" for e in entries]
        embedder = get_embedder()

        if embedder is None:
            self.stdout.write(self.style.WARNING(
                '  sentence-transformers is unavailable; using deterministic fallback vectors.'
            ))
            return [generate_embedding(doc) for doc in docs]

        self.stdout.write(f'  Embedding {len(docs)} entries with all-MiniLM-L6-v2...')
        vectors = embedder.encode(
            docs,
            normalize_embeddings=True,
            batch_size=max(1, batch_size),
            show_progress_bar=False,
        )
        return [vector.tolist() if hasattr(vector, 'tolist') else list(vector)
                for vector in vectors]
