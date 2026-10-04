"""Complete Vault access for MCP, sharing the website's owner and version checks."""
from typing import Annotated, Any, Literal
from pydantic import Field
from notes import NoteWrite, Categories, Operation, MigrationApply
from notes_vault import TRASH

Offset = Annotated[int, Field(ge=0)]
Limit = Annotated[int, Field(ge=1, le=50)]
TextLimit = Annotated[int, Field(ge=1, le=20000)]


def install(tool, uid, notes):
    def snapshot(write=False, refresh=False):
        return notes['vault'](uid('study:notes:write' if write else 'study:read')).snapshot(refresh=refresh)

    def find(snap, reference):
        rows = [r for r in snap['records'] if r['name'] == reference or r.get('id') == reference]
        if len(rows) != 1:
            raise ValueError('筆記不存在或 ID 不唯一；請使用完整路徑')
        return rows[0]

    def page(rows, offset, limit):
        return {'items': rows[offset:offset+limit], 'total': len(rows),
                'next_offset': offset+limit if offset+limit < len(rows) else None}

    def metadata(r):
        return {k: r.get(k) for k in ('name', 'id', 'title', 'sha', 'updated', 'categories', 'tags', 'error')}

    @tool()
    def list_notes(query: str = '', folder: str = '', category: str = '', tag: str = '',
                   view: Literal['all', 'trash', 'unclassified', 'unlinked', 'broken'] = 'all',
                   offset: Offset = 0, limit: Limit = 20, refresh: bool = False) -> dict[str, Any]:
        """Full-text search/filter notes and trash; inspect categories/tags and organization issues. Returns head for move/delete/restore and SHA for edits. refresh checks GitHub."""
        snap = snapshot(refresh=refresh)
        rows = []
        for r in snap['records']:
            trash = r['name'].startswith(TRASH+'/')
            if trash != (view == 'trash'): continue
            if folder and not r['name'].startswith(folder.rstrip('/')+'/'): continue
            if category and category not in r.get('categories', []): continue
            if tag and tag.lstrip('#') not in r.get('tags', []): continue
            if query.casefold() not in (r['name']+' '+r['content']).casefold(): continue
            if view == 'unclassified' and r.get('categories'): continue
            if view == 'unlinked' and (r.get('links') or r.get('backlinks')): continue
            if view == 'broken' and not (r.get('error') or any(x['status'] != 'resolved' for x in r.get('links', []))): continue
            rows.append(metadata(r))
        active = [r for r in snap['records'] if not r['name'].startswith(TRASH+'/')]
        return {**page(rows, offset, limit), 'head': snap['head'], 'stale': snap.get('stale', False),
                'warning': snap.get('warning'), 'categories': sorted({c for r in active for c in r.get('categories', [])}),
                'tags': sorted({t for r in active for t in r.get('tags', [])})}

    @tool()
    def read_note(reference: str, offset: Offset = 0, limit: TextLimit = 10000) -> dict[str, Any]:
        """Read Markdown by stable ID or full path, including trash. Page until next_offset is null before rewriting; preserve frontmatter and study_id."""
        snap = snapshot(); r = find(snap, reference); text = r['content']
        return {**metadata(r), 'head': snap['head'], 'text': text[offset:offset+limit],
                'total_chars': len(text), 'next_offset': offset+limit if offset+limit < len(text) else None,
                'stale': snap.get('stale', False)}

    @tool()
    def inspect_note_relations(reference: str = '', offset: Offset = 0, limit: Limit = 20) -> dict[str, Any]:
        """Read graph edges, incoming backlinks and unresolved links. Filter by stable ID/path or page all outgoing edges."""
        snap = snapshot(); rows = [find(snap, reference)] if reference else snap['records']
        edges = [{'source': r['name'], 'source_id': r.get('id'), **link}
                 for r in rows if not r['name'].startswith(TRASH+'/') for link in r.get('links', [])]
        return {**page(edges, offset, limit), 'head': snap['head'],
                'backlinks': page(rows[0].get('backlinks', []), offset, limit) if reference else None}

    @tool(write=True, permission='study:notes:write', destructive=True, idempotent=False)
    def write_note(path: str, content: str, sha: str | None = None) -> dict[str, Any]:
        """Create or replace complete Markdown at a Vault-root path (max 200KB). sha must equal the current blob SHA for updates; null only creates. Preserves/assigns stable ID. Edit tags, frontmatter and [[id:UUID|label]] links here. A conflict requires re-reading; never blindly retry."""
        result = notes['write'](path, NoteWrite(content=content, sha=sha), True, uid('study:notes:write'))
        return {k: v for k, v in result.items() if k != 'content'}

    @tool(write=True, permission='study:notes:write', destructive=True, idempotent=False)
    def set_note_categories(reference: str, values: list[str], sha: str) -> dict[str, Any]:
        """Replace categories with these values (empty removes all). Requires current SHA. Keeps all other Markdown/frontmatter."""
        owner = uid('study:notes:write'); r = find(snapshot(True), reference)
        return notes['categories'](r['name'], Categories(sha=sha, values=values), owner)

    @tool(write=True, permission='study:notes:write', destructive=True, idempotent=False)
    def manage_note(action: Literal['move', 'delete', 'restore'], reference: str, head: str,
                    destination: str = '') -> dict[str, Any]:
        """Move/rename, soft-delete to trash, or restore (optionally to destination). Requires current Vault head from list/read. Legacy incoming links block moves until migrated. No permanent deletion."""
        owner = uid('study:notes:write'); r = find(snapshot(True), reference)
        return notes['operation'](Operation(action=action, path=r['name'], destination=destination, head=head), owner)

    @tool()
    def preview_note_migration(offset: Offset = 0, limit: Limit = 20, token: str = '') -> dict[str, Any]:
        """Preview assignment of stable IDs and conversion of unambiguous links; never modifies GitHub. First call without token creates preview; paginate the same preview with returned token."""
        owner = uid()
        if token:
            import json
            v = notes['vault'](owner)
            payload = json.loads(v.preview.read_text())
            if payload['token'] != token or payload['repo'] != v.cfg['repo'] or payload['branch'] != v.cfg['branch']:
                raise ValueError('預覽已更換，請重新產生')
            report = [{**{k: val for k, val in r.items() if k not in ('before', 'after')}, 'changed': 'after' in r} for r in payload['report']]
        else:
            payload = notes['migration_preview'](owner); report = payload['report']
        return {**{k: payload[k] for k in ('token', 'head', 'created')}, **page(report, offset, limit),
                'changed': sum(bool(r.get('changed')) for r in report),
                'blocked': sum(bool(r.get('error')) for r in report)}

    @tool()
    def read_note_migration_diff(token: str, path: str, offset: Offset = 0, limit: TextLimit = 10000) -> dict[str, Any]:
        """Read bounded before/after Markdown from a migration preview. Review changes before applying."""
        row = notes['migration_diff'](token, path, uid())
        result = {k: v for k, v in row.items() if k not in ('before', 'after')}
        for key in ('before', 'after'):
            text = row.get(key, '')
            result[key] = {'text': text[offset:offset+limit], 'total_chars': len(text),
                           'next_offset': offset+limit if offset+limit < len(text) else None}
        return result

    @tool(write=True, permission='study:notes:write', destructive=True, idempotent=False)
    def apply_note_migration(token: str) -> dict[str, Any]:
        """Apply the reviewed preview atomically against its expected Git head, asynchronously. Poll returned job until done and verify commit. Does not apply unresolved links. Never retry after uncertain completion without checking status/Git."""
        return notes['migration_apply'](MigrationApply(token=token), True, uid('study:notes:write'))

    @tool()
    def get_note_migration_status(job: str) -> dict[str, Any]:
        """Check migration job state and final commit receipt; failed means inspect error before any retry."""
        return notes['migration_status'](job, uid())
