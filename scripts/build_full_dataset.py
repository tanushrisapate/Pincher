import os
import sys
import json
import time
import io
import hashlib
import random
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

BASE_DIR = Path("c:/Users/ASUS/Desktop/PIncher")
DATASET_DIR = BASE_DIR / "dataset"
DF2_ROOT = Path("C:/Users/ASUS/Downloads/archive (2)/train/train")
DF2_ANNOS_DIR = DF2_ROOT / "annos"
DF2_IMAGES_DIR = DF2_ROOT / "image"
TOTAL_FILES = 191961

CLASSES = ["bottoms", "dresses", "outerwear", "tops"]

DF2_MAPPING = {
    1: "tops",       # short_sleeved_shirt
    2: "tops",       # long_sleeved_shirt
    3: "outerwear",  # short_sleeved_outwear
    4: "outerwear",  # long_sleeved_outwear
    5: "tops",       # vest
    6: "tops",       # sling
    7: "bottoms",    # shorts
    8: "bottoms",    # trousers
    9: "bottoms",    # skirt
    10: "dresses",   # short_sleeved_dress
    11: "dresses",   # long_sleeved_dress
    12: "dresses",   # vest_dress
    13: "dresses"    # sling_dress
}

DF2_CATEGORY_NAMES = {
    1: "short_sleeved_shirt",
    2: "long_sleeved_shirt",
    3: "short_sleeved_outwear",
    4: "long_sleeved_outwear",
    5: "vest",
    6: "sling",
    7: "shorts",
    8: "trousers",
    9: "skirt",
    10: "short_sleeved_dress",
    11: "long_sleeved_dress",
    12: "vest_dress",
    13: "sling_dress"
}

# Approved quotas (strictly 1 crop per pair_id per class)
QUOTAS = {
    "train": 1200,
    "val": 250,
    "test": 250
}

def assign_split_by_pair_id(pair_id):
    """Deterministic cryptographic hash assignment: 70% train, 15% val, 15% test."""
    hash_hex = hashlib.sha256(f"deepfashion2_pair_{pair_id}".encode("utf-8")).hexdigest()
    bucket = int(hash_hex, 16) % 100
    if bucket < 70:
        return "train"
    elif bucket < 85:
        return "val"
    else:
        return "test"

def letterbox_crop(crop_img, target_size=224, pad_color=(128, 128, 128)):
    """Pads a crop symmetrically to square preserving aspect ratio without distortion."""
    w, h = crop_img.size
    scale = float(target_size) / max(w, h)
    new_w = min(target_size, max(1, int(round(w * scale))))
    new_h = min(target_size, max(1, int(round(h * scale))))
    
    resized = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (target_size, target_size), pad_color)
    paste_x = (target_size - new_w) // 2
    paste_y = (target_size - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y))
    return canvas

def build_dataset():
    print("=" * 70)
    print(" PINCHER PRODUCTION DATASET BUILDER (PHASE 2 EXTRACTION)")
    print("=" * 70)
    print(f"Target Directory: {DATASET_DIR}")
    print(f"Classes (4): {CLASSES}")
    print(f"Quotas: {QUOTAS} (Total target: {sum(QUOTAS.values())} per class; {sum(QUOTAS.values()) * len(CLASSES)} total)")
    print("=" * 70)

    # Pre-flight safety checks: ensure no existing image or manifest files are overwritten
    if DATASET_DIR.exists():
        existing_files = [p for p in DATASET_DIR.rglob("*") if p.is_file()]
        if existing_files:
            raise RuntimeError(f"Safety violation: {DATASET_DIR} already contains files: {existing_files[:5]}")
    
    for split in ["train", "val", "test"]:
        for cls_name in CLASSES:
            (DATASET_DIR / split / cls_name).mkdir(parents=True, exist_ok=True)

    start_total_time = time.time()
    
    # -------------------------------------------------------------------------
    # PASS 1: Lightweight In-Memory Cataloging
    # -------------------------------------------------------------------------
    print("\n[Pass 1/3] Cataloging 191,961 DeepFashion2 annotations...")
    candidates = {s: defaultdict(list) for s in ["train", "val", "test"]}
    pair_ids_by_split = {s: set() for s in ["train", "val", "test"]}
    
    start_pass1 = time.time()
    for img_idx in range(1, TOTAL_FILES + 1):
        filename = f"{img_idx:06d}.json"
        anno_path = DF2_ANNOS_DIR / filename
        
        if not anno_path.exists():
            continue
            
        with open(anno_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        raw_pair_id = data.get("pair_id")
        if raw_pair_id is None or not isinstance(raw_pair_id, int) or raw_pair_id <= 0:
            assigned_split = "train"
            pair_id_for_grouping = f"invalid_{img_idx}"
        else:
            pair_id_for_grouping = raw_pair_id
            assigned_split = assign_split_by_pair_id(raw_pair_id)
            pair_ids_by_split[assigned_split].add(raw_pair_id)
            
        for item_key, item_val in data.items():
            if not item_key.startswith("item") or not isinstance(item_val, dict):
                continue
                
            cat_id = item_val.get("category_id")
            if cat_id not in DF2_MAPPING:
                continue
                
            target_class = DF2_MAPPING[cat_id]
            bbox = item_val.get("bounding_box")
            if not bbox or len(bbox) != 4:
                continue
                
            x1, y1, x2, y2 = bbox
            w = x2 - x1
            h = y2 - y1
            if w < 60 or h < 60:
                continue
            aspect = w / float(h)
            if aspect < 0.2 or aspect > 5.0:
                continue
                
            candidate = {
                "pair_id": pair_id_for_grouping,
                "img_idx": img_idx,
                "item_key": item_key,
                "cat_id": cat_id,
                "bbox": [x1, y1, x2, y2]
            }
            candidates[assigned_split][target_class].append(candidate)
            
        if img_idx % 50000 == 0 or img_idx == TOTAL_FILES:
            elapsed = time.time() - start_pass1
            print(f"  Cataloged {img_idx:>6d} / {TOTAL_FILES} files ({img_idx/TOTAL_FILES*100:5.1f}%) | Elapsed: {elapsed:5.1f}s")
            sys.stdout.flush()

    # Integrity Assertions
    assert len(pair_ids_by_split["train"].intersection(pair_ids_by_split["val"])) == 0, "Train-Val pair_id overlap!"
    assert len(pair_ids_by_split["train"].intersection(pair_ids_by_split["test"])) == 0, "Train-Test pair_id overlap!"
    assert len(pair_ids_by_split["val"].intersection(pair_ids_by_split["test"])) == 0, "Val-Test pair_id overlap!"
    print(">>> Empirical Group Isolation Asserted: Zero pair_id overlap across splits. <<<")

    # -------------------------------------------------------------------------
    # PASS 2: Deterministic Sampling (Strictly 1 Crop per pair_id per Class)
    # -------------------------------------------------------------------------
    print("\n[Pass 2/3] Performing deterministic 1-crop-per-pair sampling...")
    selected_items_by_image = defaultdict(list)
    selected_summary = {s: Counter() for s in ["train", "val", "test"]}
    
    for cls in CLASSES:
        for split in ["train", "val", "test"]:
            quota = QUOTAS[split]
            pool = candidates[split][cls]
            
            # Deterministic sort
            sorted_pool = sorted(pool, key=lambda x: (str(x["pair_id"]), x["img_idx"], x["item_key"]))
            
            # Seeded shuffle
            rng = random.Random(42)
            shuffled_pool = list(sorted_pool)
            rng.shuffle(shuffled_pool)
            
            # Select strictly 1 crop per pair_id
            selected_for_class_split = []
            seen_pids = set()
            for item in shuffled_pool:
                pid = item["pair_id"]
                if pid not in seen_pids:
                    seen_pids.add(pid)
                    item_record = dict(item)
                    item_record["split"] = split
                    item_record["target_class"] = cls
                    selected_for_class_split.append(item_record)
                    selected_items_by_image[item["img_idx"]].append(item_record)
                    if len(selected_for_class_split) >= quota:
                        break
                        
            count_got = len(selected_for_class_split)
            selected_summary[split][cls] = count_got
            if count_got < quota:
                raise RuntimeError(f"Quota deficit for {cls} in {split}: needed {quota}, got {count_got}")
            print(f"  Selected {count_got:>4d} / {quota} unique garments for {cls:<10} in {split:<5} (Unique pair_ids: {len(seen_pids)})")

    total_selected = sum(sum(c.values()) for c in selected_summary.values())
    print(f"\nTotal garments selected for extraction: {total_selected} across {len(selected_items_by_image)} source images.")

    # -------------------------------------------------------------------------
    # PASS 3: Image Extraction, Padding, Letterboxing, Hashing & Manifest
    # -------------------------------------------------------------------------
    print("\n[Pass 3/3] Extracting image crops, letterboxing, hashing, and writing to disk...")
    manifest_records = []
    seen_hashes = {}  # hash -> crop_id
    duplicate_hash_collisions = 0
    extracted_crops_count = 0
    
    start_pass3 = time.time()
    sorted_image_indices = sorted(selected_items_by_image.keys())
    
    for step, img_idx in enumerate(sorted_image_indices, 1):
        img_filename = f"{img_idx:06d}.jpg"
        img_path = DF2_IMAGES_DIR / img_filename
        
        if not img_path.exists():
            raise FileNotFoundError(f"Source image missing: {img_path}")
            
        with Image.open(img_path) as full_img:
            full_rgb = full_img.convert("RGB")
            w_img, h_img = full_rgb.size
            
            for item in selected_items_by_image[img_idx]:
                split = item["split"]
                target_cls = item["target_class"]
                pair_id = item["pair_id"]
                item_key = item["item_key"]
                cat_id = item["cat_id"]
                x1, y1, x2, y2 = item["bbox"]
                
                # Compute 10% proportional padding
                w_box = x2 - x1
                h_box = y2 - y1
                pad_x = int(round(0.10 * w_box))
                pad_y = int(round(0.10 * h_box))
                
                px1 = max(0, x1 - pad_x)
                py1 = max(0, y1 - pad_y)
                px2 = min(w_img, x2 + pad_x)
                py2 = min(h_img, y2 + pad_y)
                
                raw_crop = full_rgb.crop((px1, py1, px2, py2))
                letterboxed_crop = letterbox_crop(raw_crop, target_size=224, pad_color=(128, 128, 128))
                
                # Render exact JPEG bytes
                buffer = io.BytesIO()
                letterboxed_crop.save(buffer, format="JPEG", quality=92, optimize=True)
                jpeg_bytes = buffer.getvalue()
                crop_sha256 = hashlib.sha256(jpeg_bytes).hexdigest()
                
                crop_id = f"df2_{img_idx:06d}_{item_key}"
                dest_file = DATASET_DIR / split / target_cls / f"{crop_id}.jpg"
                
                # Hash collision tracking
                if crop_sha256 in seen_hashes:
                    prev_id, prev_split, prev_cls = seen_hashes[crop_sha256]
                    duplicate_hash_collisions += 1
                    print(f"  [HASH COLLISION] {crop_id} matches {prev_id} (Split: {split} vs {prev_split})")
                    if split != prev_split:
                        raise RuntimeError(f"FATAL: Cross-split duplicate hash collision between {crop_id} and {prev_id}!")
                else:
                    seen_hashes[crop_sha256] = (crop_id, split, target_cls)
                    
                # Write file to disk
                with open(dest_file, "wb") as f_out:
                    f_out.write(jpeg_bytes)
                    
                extracted_crops_count += 1
                
                # Build manifest record
                manifest_records.append({
                    "crop_id": crop_id,
                    "source_image": img_filename,
                    "pair_id": pair_id,
                    "df2_category_id": cat_id,
                    "df2_category_name": DF2_CATEGORY_NAMES[cat_id],
                    "target_class": target_cls,
                    "class_index": CLASSES.index(target_cls),
                    "split": split,
                    "raw_bbox": [x1, y1, x2, y2],
                    "padded_bbox": [px1, py1, px2, py2],
                    "crop_sha256": crop_sha256
                })
                
        if step % 1000 == 0 or step == len(sorted_image_indices):
            elapsed = time.time() - start_pass3
            print(f"  Extracted {extracted_crops_count:>5d} / {total_selected} crops ({step:>5d}/{len(sorted_image_indices)} source images) | Elapsed: {elapsed:5.1f}s")
            sys.stdout.flush()

    # Write Manifest JSON
    manifest_path = DATASET_DIR / "manifest.json"
    print(f"\nWriting dataset manifest to {manifest_path}...")
    manifest_payload = {
        "dataset_name": "Pincher Fashion 4-Class Dataset (DeepFashion2 Subset)",
        "classes": CLASSES,
        "class_to_idx": {cls: idx for idx, cls in enumerate(CLASSES)},
        "quotas": QUOTAS,
        "total_crops": len(manifest_records),
        "duplicate_hash_collisions": duplicate_hash_collisions,
        "creation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "crops": manifest_records
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_payload, f, indent=2)

    # Write Canonical Classes JSON
    classes_path = DATASET_DIR / "classes.json"
    print(f"Writing canonical classes.json to {classes_path}...")
    classes_payload = {
        "categories": {idx: cls for idx, cls in enumerate(CLASSES)},
        "classes": CLASSES,
        "class_to_idx": {cls: idx for idx, cls in enumerate(CLASSES)}
    }
    with open(classes_path, "w", encoding="utf-8") as f:
        json.dump(classes_payload, f, indent=2)

    total_duration = time.time() - start_total_time
    print("\n" + "=" * 70)
    print(" EXTRACTION COMPLETED SUCCESSFULLY")
    print("=" * 70)
    print(f"Total Crops Extracted:           {extracted_crops_count} / {total_selected}")
    print(f"Duplicate Hash Collisions:       {duplicate_hash_collisions}")
    print(f"Manifest Records:                {len(manifest_records)}")
    print(f"Total Execution Time:            {total_duration:.1f}s")
    print(f"Classes JSON:                    {classes_path}")
    print(f"Manifest JSON:                   {manifest_path}")
    print("=" * 70)

if __name__ == "__main__":
    build_dataset()
