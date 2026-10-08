import os
import sys
import json
import hashlib
from pathlib import Path
from collections import Counter, defaultdict
from PIL import Image

# Ensure UTF-8 output
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

DATASET_DIR = Path("c:/Users/ASUS/Desktop/PIncher/dataset")
EXPECTED_CLASSES = ["bottoms", "dresses", "outerwear", "tops"]
EXPECTED_QUOTAS = {
    "train": 1200,
    "val": 250,
    "test": 250
}

def verify_dataset():
    print("=" * 70)
    print(" PINCHER DATASET INTEGRITY & VALIDATION VERIFIER")
    print("=" * 70)
    print(f"Dataset Path: {DATASET_DIR}")
    print("=" * 70)

    if not DATASET_DIR.exists():
        raise FileNotFoundError(f"Dataset directory does not exist: {DATASET_DIR}")

    manifest_path = DATASET_DIR / "manifest.json"
    classes_path = DATASET_DIR / "classes.json"

    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest missing: {manifest_path}")
    if not classes_path.exists():
        raise FileNotFoundError(f"classes.json missing: {classes_path}")

    # 1. Load Classes JSON
    with open(classes_path, "r", encoding="utf-8") as f:
        classes_data = json.load(f)
    print(f"[1/6] classes.json verified: {classes_data.get('classes')}")
    assert classes_data.get("classes") == EXPECTED_CLASSES, f"Class list mismatch in {classes_path}"

    # 2. Load Manifest
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest_crops = manifest_data.get("crops", [])
    print(f"[2/6] manifest.json loaded: {len(manifest_crops)} recorded crops.")
    manifest_lookup = {c["crop_id"]: c for c in manifest_crops}

    # 3. Scan disk files
    print("\n[3/6] Scanning exported image files on disk...")
    disk_counts = {s: Counter() for s in ["train", "val", "test"]}
    disk_hashes_by_split = {s: set() for s in ["train", "val", "test"]}
    pair_ids_by_split = {s: set() for s in ["train", "val", "test"]}
    
    corrupted_images = 0
    dimension_errors = 0
    hash_mismatches = 0
    manifest_missing_files = 0
    total_files_scanned = 0

    for split in ["train", "val", "test"]:
        split_dir = DATASET_DIR / split
        for cls in EXPECTED_CLASSES:
            cls_dir = split_dir / cls
            if not cls_dir.exists():
                raise FileNotFoundError(f"Class folder missing: {cls_dir}")
                
            image_files = list(cls_dir.glob("*.jpg"))
            for img_p in image_files:
                total_files_scanned += 1
                crop_id = img_p.stem
                
                # Check manifest entry
                if crop_id not in manifest_lookup:
                    manifest_missing_files += 1
                    continue
                m_rec = manifest_lookup[crop_id]
                
                # Check PIL readability and dimensions
                try:
                    with Image.open(img_p) as im:
                        im.verify()
                    with Image.open(img_p) as im:
                        w, h = im.size
                        if w != 224 or h != 224:
                            dimension_errors += 1
                except Exception as e:
                    corrupted_images += 1
                    print(f"  [CORRUPTED IMAGE] {img_p}: {e}")
                    continue

                # Recalculate SHA-256 on disk
                with open(img_p, "rb") as f_img:
                    actual_sha256 = hashlib.sha256(f_img.read()).hexdigest()
                    
                if actual_sha256 != m_rec["crop_sha256"]:
                    hash_mismatches += 1
                    print(f"  [HASH MISMATCH] {img_p}: disk={actual_sha256} vs manifest={m_rec['crop_sha256']}")
                    
                disk_counts[split][cls] += 1
                disk_hashes_by_split[split].add(actual_sha256)
                pair_ids_by_split[split].add(m_rec["pair_id"])

    print(f"  Total disk image files scanned: {total_files_scanned}")
    print(f"  Corrupted images:                {corrupted_images}")
    print(f"  Dimension errors (not 224x224):  {dimension_errors}")
    print(f"  Disk-to-manifest hash mismatches:{hash_mismatches}")
    print(f"  Files missing from manifest:     {manifest_missing_files}")

    assert corrupted_images == 0, f"Found {corrupted_images} corrupted images!"
    assert dimension_errors == 0, f"Found {dimension_errors} images with incorrect dimensions!"
    assert hash_mismatches == 0, f"Found {hash_mismatches} hash mismatches!"
    assert manifest_missing_files == 0, f"Found {manifest_missing_files} unrecorded files!"

    # 4. Verify Class Counts and Quotas
    print("\n[4/6] Verifying per-class and per-split quotas...")
    print(f"{'Class':<12} | {'Train (Actual/Exp)':<20} | {'Val (Actual/Exp)':<18} | {'Test (Actual/Exp)':<18} | {'Total':<10}")
    print("-" * 80)
    for cls in EXPECTED_CLASSES:
        t_act, t_exp = disk_counts["train"][cls], EXPECTED_QUOTAS["train"]
        v_act, v_exp = disk_counts["val"][cls], EXPECTED_QUOTAS["val"]
        s_act, s_exp = disk_counts["test"][cls], EXPECTED_QUOTAS["test"]
        tot = t_act + v_act + s_act
        print(f"{cls:<12} | {f'{t_act} / {t_exp}':<20} | {f'{v_act} / {v_exp}':<18} | {f'{s_act} / {s_exp}':<18} | {tot:<10d}")
        assert t_act == t_exp, f"Quota mismatch in train for {cls}!"
        assert v_act == v_exp, f"Quota mismatch in val for {cls}!"
        assert s_act == s_exp, f"Quota mismatch in test for {cls}!"
    print("-" * 80)

    # 5. Verify Pair ID Disjointness
    print("\n[5/6] Verifying pair_id group isolation across splits...")
    overlap_tv = pair_ids_by_split["train"].intersection(pair_ids_by_split["val"])
    overlap_tt = pair_ids_by_split["train"].intersection(pair_ids_by_split["test"])
    overlap_vt = pair_ids_by_split["val"].intersection(pair_ids_by_split["test"])
    
    print(f"  Unique pair_ids in Train:      {len(pair_ids_by_split['train'])}")
    print(f"  Unique pair_ids in Validation: {len(pair_ids_by_split['val'])}")
    print(f"  Unique pair_ids in Test:       {len(pair_ids_by_split['test'])}")
    print(f"  Train / Validation pair overlap: {len(overlap_tv)}")
    print(f"  Train / Test pair overlap:       {len(overlap_tt)}")
    print(f"  Validation / Test pair overlap:  {len(overlap_vt)}")
    
    assert len(overlap_tv) == 0, f"LEAKAGE: {len(overlap_tv)} overlapping pair_ids between train and val!"
    assert len(overlap_tt) == 0, f"LEAKAGE: {len(overlap_tt)} overlapping pair_ids between train and test!"
    assert len(overlap_vt) == 0, f"LEAKAGE: {len(overlap_vt)} overlapping pair_ids between val and test!"
    print("  >>> Zero pair_id group leakage confirmed! <<<")

    # 6. Verify Hash Disjointness Across Splits
    print("\n[6/6] Verifying image content hash uniqueness and cross-split disjointness...")
    hash_overlap_tv = disk_hashes_by_split["train"].intersection(disk_hashes_by_split["val"])
    hash_overlap_tt = disk_hashes_by_split["train"].intersection(disk_hashes_by_split["test"])
    hash_overlap_vt = disk_hashes_by_split["val"].intersection(disk_hashes_by_split["test"])
    
    print(f"  Total Unique Image Hashes in Train:      {len(disk_hashes_by_split['train'])}")
    print(f"  Total Unique Image Hashes in Validation: {len(disk_hashes_by_split['val'])}")
    print(f"  Total Unique Image Hashes in Test:       {len(disk_hashes_by_split['test'])}")
    print(f"  Train / Val Hash Collisions:             {len(hash_overlap_tv)}")
    print(f"  Train / Test Hash Collisions:            {len(hash_overlap_tt)}")
    print(f"  Val / Test Hash Collisions:              {len(hash_overlap_vt)}")
    
    assert len(hash_overlap_tv) == 0, f"LEAKAGE: {len(hash_overlap_tv)} hash collisions between train and val!"
    assert len(hash_overlap_tt) == 0, f"LEAKAGE: {len(hash_overlap_tt)} hash collisions between train and test!"
    assert len(hash_overlap_vt) == 0, f"LEAKAGE: {len(hash_overlap_vt)} hash collisions between val and test!"
    print("  >>> Zero cross-split hash collisions confirmed! <<<")

    # Overall Summary
    total_expected = sum(EXPECTED_QUOTAS.values()) * len(EXPECTED_CLASSES)
    print("\n" + "=" * 70)
    print(" INTEGRITY AUDIT PASSED: 100% COMPLIANT")
    print("=" * 70)
    print(f"Total Verified Crops:   {total_files_scanned} / {total_expected}")
    print(f"Corrupted Images:       0")
    print(f"Group Leakage:          0")
    print(f"Cross-Split Collisions: 0")
    print(f"Manifest Consistency:   100%")
    print("=" * 70)

if __name__ == "__main__":
    verify_dataset()
