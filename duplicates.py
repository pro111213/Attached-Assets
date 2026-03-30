#!/usr/bin/env python3
"""
Duplicate File Finder & Cleaner

Scans a directory recursively for duplicate files using MD5 hashes.
By default runs in dry-run mode (no files are deleted).
Use --delete to remove duplicates after confirmation.
"""

import os
import hashlib
import argparse
import sys
from collections import defaultdict


# Directories to skip during scanning
SKIP_DIRS = {".git", "node_modules", "__pycache__"}

# Chunk size for buffered file reading (1 MB)
CHUNK_SIZE = 1024 * 1024


def parse_args():
    """Parse and return command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Find and optionally delete duplicate files in a directory.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python duplicates.py --path /some/folder
  python duplicates.py --path /some/folder --delete
  python duplicates.py --path /some/folder --min-size 1024
  python duplicates.py --path /some/folder --follow-symlinks --delete
        """,
    )
    parser.add_argument(
        "--path",
        required=True,
        help="Path to the folder to scan for duplicates.",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        default=False,
        help="Delete duplicate files (prompts for confirmation). Overrides dry-run.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Show what would be deleted without actually deleting. Enabled by default unless --delete is set.",
    )
    parser.add_argument(
        "--follow-symlinks",
        action="store_true",
        default=False,
        help="Follow symbolic links during directory traversal.",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=1,
        metavar="BYTES",
        help="Minimum file size in bytes to consider (default: 1). Files smaller than this are ignored.",
    )
    return parser.parse_args()


def compute_md5(filepath, chunk_size=CHUNK_SIZE):
    """
    Compute the MD5 hash of a file using buffered reading.

    Args:
        filepath: Absolute path to the file.
        chunk_size: Number of bytes to read per chunk.

    Returns:
        The hex MD5 digest string, or None if the file could not be read.
    """
    hasher = hashlib.md5()
    try:
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()
    except PermissionError:
        print(f"  [WARNING] Permission denied: {filepath}", file=sys.stderr)
        return None
    except OSError as exc:
        print(f"  [WARNING] Could not read file ({exc}): {filepath}", file=sys.stderr)
        return None


def scan_files(root_path, follow_symlinks=False, min_size=1):
    """
    Walk the directory tree and yield (absolute_path, size) for each eligible file.

    Skips directories listed in SKIP_DIRS. Handles permission errors gracefully.

    Args:
        root_path: The root directory to scan.
        follow_symlinks: Whether to follow symbolic links.
        min_size: Minimum file size in bytes.

    Yields:
        Tuples of (absolute_path, file_size_in_bytes).
    """
    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=follow_symlinks):
        # Prune skipped directories in-place so os.walk does not descend into them
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]

        for filename in filenames:
            filepath = os.path.abspath(os.path.join(dirpath, filename))

            # Skip symlinks to files unless --follow-symlinks is set
            if not follow_symlinks and os.path.islink(filepath):
                continue

            try:
                size = os.path.getsize(filepath)
            except OSError as exc:
                print(
                    f"  [WARNING] Could not stat file ({exc}): {filepath}",
                    file=sys.stderr,
                )
                continue

            if size < min_size:
                continue

            yield filepath, size


def find_duplicates(root_path, follow_symlinks=False, min_size=1):
    """
    Scan the directory and group files by MD5 hash.

    First groups files by size (cheap check) to avoid hashing files that
    cannot possibly be duplicates. Then hashes files that share a size.

    Args:
        root_path: The root directory to scan.
        follow_symlinks: Whether to follow symbolic links.
        min_size: Minimum file size in bytes.

    Returns:
        A tuple (files_scanned, size_groups) where:
            - files_scanned: total number of files examined
            - size_groups: dict mapping MD5 hash -> list of (path, size) tuples
              (only groups with 2+ entries are included)
    """
    # Step 1: Group files by size
    size_map = defaultdict(list)  # size -> [(path, size), ...]
    files_scanned = 0

    print(f"Scanning: {root_path}")
    for filepath, size in scan_files(root_path, follow_symlinks, min_size):
        size_map[size].append((filepath, size))
        files_scanned += 1

    print(f"  {files_scanned} file(s) found. Hashing candidates...")

    # Step 2: For each size group with 2+ files, compute MD5 hashes
    hash_map = defaultdict(list)  # md5 -> [(path, size), ...]

    for size, file_list in size_map.items():
        if len(file_list) < 2:
            # Only one file of this size — cannot be a duplicate
            continue
        for filepath, fsize in file_list:
            md5 = compute_md5(filepath)
            if md5 is not None:
                hash_map[md5].append((filepath, fsize))

    # Step 3: Keep only groups with actual duplicates
    duplicate_groups = {
        md5: entries for md5, entries in hash_map.items() if len(entries) >= 2
    }

    return files_scanned, duplicate_groups


def print_duplicate_groups(duplicate_groups):
    """
    Print each duplicate group with the hash and file paths.

    Args:
        duplicate_groups: dict mapping MD5 hash -> list of (path, size) tuples.
    """
    if not duplicate_groups:
        print("\nNo duplicate files found.")
        return

    print("\n--- Duplicate Groups ---")
    for md5, entries in duplicate_groups.items():
        print(f"\nHash: {md5}  ({len(entries)} copies)")
        for i, (path, size) in enumerate(entries):
            marker = "  [KEEP]  " if i == 0 else "  [DUP]   "
            print(f"{marker}{path}  ({size:,} bytes)")


def compute_summary(duplicate_groups):
    """
    Calculate summary statistics from the duplicate groups.

    Args:
        duplicate_groups: dict mapping MD5 hash -> list of (path, size) tuples.

    Returns:
        A tuple (num_groups, num_dup_files, bytes_freeable) where:
            - num_groups: number of distinct duplicate hash groups
            - num_dup_files: total number of duplicate files (excludes the keeper)
            - bytes_freeable: total bytes that can be freed by deleting duplicates
    """
    num_groups = len(duplicate_groups)
    num_dup_files = 0
    bytes_freeable = 0

    for entries in duplicate_groups.values():
        # First entry is kept; the rest are duplicates
        duplicates = entries[1:]
        num_dup_files += len(duplicates)
        bytes_freeable += sum(size for _, size in duplicates)

    return num_groups, num_dup_files, bytes_freeable


def delete_duplicates(duplicate_groups):
    """
    Delete duplicate files (all but the first entry in each group).

    Handles missing files and permission errors gracefully.

    Args:
        duplicate_groups: dict mapping MD5 hash -> list of (path, size) tuples.

    Returns:
        A tuple (deleted_count, freed_bytes).
    """
    deleted_count = 0
    freed_bytes = 0

    for entries in duplicate_groups.values():
        # Skip the first file (the "keeper")
        for path, size in entries[1:]:
            try:
                os.remove(path)
                print(f"  Deleted: {path}")
                deleted_count += 1
                freed_bytes += size
            except FileNotFoundError:
                print(f"  [WARNING] File already gone: {path}", file=sys.stderr)
            except PermissionError:
                print(f"  [WARNING] Permission denied, skipping: {path}", file=sys.stderr)
            except OSError as exc:
                print(f"  [WARNING] Could not delete ({exc}): {path}", file=sys.stderr)

    return deleted_count, freed_bytes


def prompt_confirmation(num_dup_files, bytes_freeable):
    """
    Prompt the user to confirm deletion.

    Args:
        num_dup_files: Number of files that will be deleted.
        bytes_freeable: Bytes that will be freed.

    Returns:
        True if the user confirms, False otherwise.
    """
    print(
        f"\nAbout to delete {num_dup_files} duplicate file(s) "
        f"({bytes_freeable:,} bytes / {bytes_freeable / (1024 ** 2):.2f} MB)."
    )
    answer = input("Are you sure? [y/N] ").strip().lower()
    return answer == "y"


def main():
    args = parse_args()

    # Resolve and validate the target path
    root_path = os.path.abspath(args.path)
    if not os.path.isdir(root_path):
        print(f"Error: '{root_path}' is not a valid directory.", file=sys.stderr)
        sys.exit(1)

    # Determine effective mode: --delete takes precedence over --dry-run
    is_delete_mode = args.delete
    is_dry_run = not is_delete_mode  # dry-run is the default unless --delete is set

    mode_label = "DELETE MODE" if is_delete_mode else "DRY-RUN MODE"
    print(f"[{mode_label}] Minimum file size: {args.min_size} byte(s)")

    # Scan and find duplicates
    files_scanned, duplicate_groups = find_duplicates(
        root_path,
        follow_symlinks=args.follow_symlinks,
        min_size=args.min_size,
    )

    # Print duplicate groups
    print_duplicate_groups(duplicate_groups)

    # Compute summary statistics
    num_groups, num_dup_files, bytes_freeable = compute_summary(duplicate_groups)

    # Perform deletion if requested
    deleted_count = 0
    freed_bytes = 0

    if is_delete_mode and num_dup_files > 0:
        if prompt_confirmation(num_dup_files, bytes_freeable):
            print("\nDeleting duplicates...")
            deleted_count, freed_bytes = delete_duplicates(duplicate_groups)
            print(f"\nDone. {deleted_count} file(s) deleted.")
        else:
            print("Deletion cancelled.")
    elif is_delete_mode and num_dup_files == 0:
        print("\nNothing to delete.")

    # Print final summary
    print("\n--- Summary ---")
    print(f"  Total files scanned   : {files_scanned:,}")
    print(f"  Duplicate groups found: {num_groups:,}")
    print(f"  Duplicate files found : {num_dup_files:,}")

    if is_delete_mode:
        print(f"  Bytes freed           : {freed_bytes:,} ({freed_bytes / (1024 ** 2):.2f} MB)")
    else:
        print(
            f"  Bytes that would be freed: {bytes_freeable:,} "
            f"({bytes_freeable / (1024 ** 2):.2f} MB)  [dry-run, no files deleted]"
        )


if __name__ == "__main__":
    main()
