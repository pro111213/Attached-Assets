# Duplicate File Finder & Cleaner

A Python 3 command-line tool that scans a directory recursively for duplicate files using MD5 hashing. By default it runs in **dry-run mode** and will never delete anything without your explicit confirmation.

## Requirements

- Python 3.6 or higher
- No third-party packages — uses only the Python standard library

## Usage

```
python duplicates.py --path <directory> [options]
```

### Options

| Flag | Default | Description |
|---|---|---|
| `--path` | *(required)* | Directory to scan |
| `--delete` | off | Actually delete duplicates (prompts for confirmation) |
| `--dry-run` | on | Show what would be deleted without deleting anything (default unless `--delete` is set) |
| `--follow-symlinks` | off | Follow symbolic links when traversing directories |
| `--min-size` | 1 | Minimum file size in bytes — files smaller than this are ignored |

## Examples

### Dry-run scan (safe, no deletions)

```bash
# Windows
python duplicates.py --path "C:\example"

# macOS / Linux
python duplicates.py --path /home/user/documents
```

### Delete duplicates (with confirmation prompt)

```bash
# Windows
python duplicates.py --path "C:\example" --delete

# macOS / Linux
python duplicates.py --path /home/user/documents --delete
```

### Ignore files smaller than 1 KB

```bash
python duplicates.py --path /home/user/downloads --min-size 1024
```

### Follow symbolic links

```bash
python duplicates.py --path /home/user/projects --follow-symlinks
```

### Combine options

```bash
python duplicates.py --path /home/user/photos --delete --min-size 4096 --follow-symlinks
```

## Output Example

```
[DRY-RUN MODE] Minimum file size: 1 byte(s)
Scanning: /home/user/documents
  42 file(s) found. Hashing candidates...

--- Duplicate Groups ---

Hash: d41d8cd98f00b204e9800998ecf8427e  (2 copies)
  [KEEP]   /home/user/documents/report.pdf  (102,400 bytes)
  [DUP]    /home/user/documents/backup/report.pdf  (102,400 bytes)

Hash: 9e107d9d372bb6826bd81d3542a419d6  (3 copies)
  [KEEP]   /home/user/documents/photo.jpg  (2,048,000 bytes)
  [DUP]    /home/user/documents/photos_old/photo.jpg  (2,048,000 bytes)
  [DUP]    /home/user/documents/archive/photo.jpg  (2,048,000 bytes)

--- Summary ---
  Total files scanned   : 42
  Duplicate groups found: 2
  Duplicate files found : 3
  Bytes that would be freed: 4,198,400 (4.00 MB)  [dry-run, no files deleted]
```

## Safety

- **Dry-run by default** — nothing is ever deleted unless you pass `--delete`.
- **Confirmation prompt** — when `--delete` is used, you are asked to type `y` before any files are removed.
- **Keeps originals** — only duplicates are deleted; the first occurrence of each file is always preserved.
- **Graceful error handling** — permission errors and missing files are reported as warnings and scanning continues.

## Skipped Directories

The following directories are automatically skipped to avoid false positives and speed up scanning:

- `.git`
- `node_modules`
- `__pycache__`
