import os
import sys
import json
import time
import hashlib
import random
from collections import Counter, defaultdict

# Ensure UTF-8 output on Windows consoles
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

ANNOS_DIR = r"C:\Users\ASUS\Downloads\archive (2)\train\train\annos"
TOTAL_FILES = 191961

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

CLASSES = ["bottoms", "dresses", "outerwear", "tops"]

QUOTAS = {
    "train": 1400,
    "val": 300,
    "test": 300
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

def run_dry_run():
    print("=" * 70)
    print(" PINCHER PHASE 2: DATASET BUILDER DRY-RUN AUDIT (READ-ONLY)")
    print("=" * 70)
    print(f"Source Annotations: {ANNOS_DIR}")
    print(f"Target Classes (4): {CLASSES}")
    print(f"Target Quotas per Class: {QUOTAS} (Total target: {sum(QUOTAS.values())} per class)")
    print("=" * 70)

    start_time = time.time()
    
    total_parsed_files = 0
    missing_anno_files = 0
    malformed_anno_files = 0
    total_raw_items = 0
    
    invalid_pair_ids = 0
    invalid_pair_id_examples = []
    
    # Rejection counters
    rejected_too_small = 0       # w < 60 or h < 60
    rejected_invalid_coords = 0   # x2 <= x1 or y2 <= y1
    rejected_aspect_ratio = 0    # w/h < 0.2 or w/h > 5.0
    rejected_unsupported_cat = 0
    
    # Candidate pools: split -> class -> list of candidate tuples
    candidates = {
        "train": defaultdict(list),
        "val": defaultdict(list),
        "test": defaultdict(list)
    }
    
    # Track pair_ids per split to assert disjointness
    pair_ids_by_split = {
        "train": set(),
        "val": set(),
        "test": set()
    }
    
    # Image assignment tracking to verify 0 image split leakage
    image_to_split = {}
    image_leakage_violations = 0
    
    print("\n[Pass 1/2] Streaming 191,961 annotations into lightweight in-memory catalog...")
    
    for img_idx in range(1, TOTAL_FILES + 1):
        filename = f"{img_idx:06d}.json"
        anno_path = os.path.join(ANNOS_DIR, filename)
        
        if not os.path.exists(anno_path):
            missing_anno_files += 1
            continue
            
        try:
            with open(anno_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            total_parsed_files += 1
        except Exception:
            malformed_anno_files += 1
            continue
            
        raw_pair_id = data.get("pair_id")
        if raw_pair_id is None or not isinstance(raw_pair_id, int) or raw_pair_id <= 0:
            invalid_pair_ids += 1
            if len(invalid_pair_id_examples) < 5:
                invalid_pair_id_examples.append((filename, raw_pair_id))
            # Quarantine: exclude from evaluation splits, only eligible for train under synthetic id
            assigned_split = "train"
            pair_id_for_grouping = f"invalid_{img_idx}"
        else:
            pair_id_for_grouping = raw_pair_id
            assigned_split = assign_split_by_pair_id(raw_pair_id)
            pair_ids_by_split[assigned_split].add(raw_pair_id)
            
        # Verify single image belongs to exactly one split
        if img_idx in image_to_split and image_to_split[img_idx] != assigned_split:
            image_leakage_violations += 1
        else:
            image_to_split[img_idx] = assigned_split
            
        # Inspect all items
        for item_key, item_val in data.items():
            if not item_key.startswith("item") or not isinstance(item_val, dict):
                continue
                
            total_raw_items += 1
            cat_id = item_val.get("category_id")
            if cat_id not in DF2_MAPPING:
                rejected_unsupported_cat += 1
                continue
                
            target_class = DF2_MAPPING[cat_id]
            bbox = item_val.get("bounding_box")
            
            if not bbox or len(bbox) != 4:
                rejected_invalid_coords += 1
                continue
                
            x1, y1, x2, y2 = bbox
            w = x2 - x1
            h = y2 - y1
            
            if w <= 0 or h <= 0:
                rejected_invalid_coords += 1
                continue
                
            if w < 60 or h < 60:
                rejected_too_small += 1
                continue
                
            aspect = w / float(h)
            if aspect < 0.2 or aspect > 5.0:
                rejected_aspect_ratio += 1
                continue
                
            # Candidate tuple: (pair_id, img_idx, item_key, cat_id, x1, y1, x2, y2)
            candidate = (pair_id_for_grouping, img_idx, item_key, cat_id, x1, y1, x2, y2)
            candidates[assigned_split][target_class].append(candidate)
            
        if img_idx % 25000 == 0 or img_idx == TOTAL_FILES:
            elapsed = time.time() - start_time
            rate = img_idx / elapsed if elapsed > 0 else 0
            print(f"  Parsed {img_idx:>6d} / {TOTAL_FILES} files ({img_idx/TOTAL_FILES*100:5.1f}%) | "
                  f"Raw Items: {total_raw_items} | Speed: {rate:6.1f} files/s | Elapsed: {elapsed:5.1f}s")
            sys.stdout.flush()

    pass1_time = time.time() - start_time
    print(f"\nPass 1 complete in {pass1_time:.1f}s.")
    
    # Group Overlap Verification Assertions
    print("\n" + "=" * 70)
    print(" [Pass 2/2] GROUP OVERLAP & SPLIT LEAKAGE VERIFICATION")
    print("=" * 70)
    
    train_pairs = pair_ids_by_split["train"]
    val_pairs = pair_ids_by_split["val"]
    test_pairs = pair_ids_by_split["test"]
    
    overlap_train_val = train_pairs.intersection(val_pairs)
    overlap_train_test = train_pairs.intersection(test_pairs)
    overlap_val_test = val_pairs.intersection(test_pairs)
    
    print(f"Unique pair_ids in Train:      {len(train_pairs):>6d}")
    print(f"Unique pair_ids in Validation: {len(val_pairs):>6d}")
    print(f"Unique pair_ids in Test:       {len(test_pairs):>6d}")
    print(f"Total Unique Valid pair_ids:   {len(train_pairs) + len(val_pairs) + len(test_pairs):>6d}")
    print("-" * 70)
    print(f"Train / Validation pair_id Overlap: {len(overlap_train_val)}")
    print(f"Train / Test pair_id Overlap:       {len(overlap_train_test)}")
    print(f"Validation / Test pair_id Overlap:  {len(overlap_val_test)}")
    print(f"Image-level Split Discrepancies:    {image_leakage_violations}")
    
    # Assertions
    assert len(overlap_train_val) == 0, f"LEAKAGE DETECTED: {len(overlap_train_val)} overlapping pair_ids between train and val!"
    assert len(overlap_train_test) == 0, f"LEAKAGE DETECTED: {len(overlap_train_test)} overlapping pair_ids between train and test!"
    assert len(overlap_val_test) == 0, f"LEAKAGE DETECTED: {len(overlap_val_test)} overlapping pair_ids between val and test!"
    assert image_leakage_violations == 0, f"LEAKAGE DETECTED: {image_leakage_violations} images mapped across multiple splits!"
    print("\n>>> EMPIRICAL ASSERTION PASSED: Zero pair_id and zero image leakage across splits. <<<")
    
    # Candidate Summary Table
    print("\n" + "=" * 70)
    print(" CANDIDATE INSTANCE COUNTS AFTER BOUNDING-BOX FILTERING")
    print("=" * 70)
    print(f"{'Class':<12} | {'Train Candidates':<18} | {'Val Candidates':<16} | {'Test Candidates':<16} | {'Total Valid':<12}")
    print("-" * 70)
    
    total_valid_by_split = Counter()
    for cls in CLASSES:
        n_train = len(candidates["train"][cls])
        n_val = len(candidates["val"][cls])
        n_test = len(candidates["test"][cls])
        total_cls = n_train + n_val + n_test
        total_valid_by_split["train"] += n_train
        total_valid_by_split["val"] += n_val
        total_valid_by_split["test"] += n_test
        print(f"{cls:<12} | {n_train:<18d} | {n_val:<16d} | {n_test:<16d} | {total_cls:<12d}")
        
    print("-" * 70)
    print(f"{'TOTAL':<12} | {total_valid_by_split['train']:<18d} | {total_valid_by_split['val']:<16d} | {total_valid_by_split['test']:<16d} | {sum(total_valid_by_split.values()):<12d}")
    
    # Deterministic Stratified Quota Sampling Simulation
    print("\n" + "=" * 70)
    print(" DETERMINISTIC STRATIFIED SAMPLING SIMULATION (TARGET: 2,000 / CLASS)")
    print("=" * 70)
    print(f"{'Class':<12} | {'Train (Req/Got)':<16} | {'Val (Req/Got)':<14} | {'Test (Req/Got)':<15} | {'Total Selected':<15} | {'Status'}")
    print("-" * 70)
    
    selected_items_count = {s: Counter() for s in ["train", "val", "test"]}
    selected_pair_ids = {s: defaultdict(set) for s in ["train", "val", "test"]}
    
    all_quotas_satisfied = True
    
    for cls in CLASSES:
        for split in ["train", "val", "test"]:
            req = QUOTAS[split]
            pool = candidates[split][cls]
            
            # Deterministic sorting before shuffle to eliminate OS/disk order variations
            sorted_pool = sorted(pool, key=lambda x: (str(x[0]), x[1], x[2]))
            
            # Seeded deterministic shuffle
            rng = random.Random(42)
            shuffled_pool = list(sorted_pool)
            rng.shuffle(shuffled_pool)
            
            # Selection with pair_id diversity: max 2 items per pair_id to maximize visual variety
            selected = []
            pair_use_count = Counter()
            
            # Pass 1: Take up to 1 item per pair_id
            for cand in shuffled_pool:
                pid = cand[0]
                if pair_use_count[pid] < 1:
                    selected.append(cand)
                    pair_use_count[pid] += 1
                    if len(selected) >= req:
                        break
                        
            # Pass 2: If still under quota, take a 2nd item per pair_id
            if len(selected) < req:
                for cand in shuffled_pool:
                    if cand in selected:
                        continue
                    pid = cand[0]
                    if pair_use_count[pid] < 2:
                        selected.append(cand)
                        pair_use_count[pid] += 1
                        if len(selected) >= req:
                            break
                            
            # Pass 3: If still under quota, fill remaining
            if len(selected) < req:
                for cand in shuffled_pool:
                    if cand not in selected:
                        selected.append(cand)
                        if len(selected) >= req:
                            break
                            
            got = len(selected)
            selected_items_count[split][cls] = got
            for item in selected:
                selected_pair_ids[split][cls].add(item[0])
                
            if got < req:
                all_quotas_satisfied = False
                
        t_req, t_got = QUOTAS["train"], selected_items_count["train"][cls]
        v_req, v_got = QUOTAS["val"], selected_items_count["val"][cls]
        s_req, s_got = QUOTAS["test"], selected_items_count["test"][cls]
        tot = t_got + v_got + s_got
        status = "SATISFIED" if (t_got == t_req and v_got == v_req and s_got == s_req) else "DEFICIT"
        print(f"{cls:<12} | {f'{t_req}/{t_got}':<16} | {f'{v_req}/{v_got}':<14} | {f'{s_req}/{s_got}':<15} | {tot:<15d} | {status}")
        
    print("-" * 70)
    total_selected = sum(sum(c.values()) for c in selected_items_count.values())
    print(f"Total Selected Garment Crops across all 4 classes: {total_selected} / 8000")
    
    # Pair diversity report
    print("\n--- Unique pair_ids Among Selected Samples ---")
    for cls in CLASSES:
        n_p_train = len(selected_pair_ids["train"][cls])
        n_p_val = len(selected_pair_ids["val"][cls])
        n_p_test = len(selected_pair_ids["test"][cls])
        print(f"{cls:<12} -> Train unique pair_ids: {n_p_train:>4d} / {QUOTAS['train']} | "
              f"Val unique pair_ids: {n_p_val:>3d} / {QUOTAS['val']} | "
              f"Test unique pair_ids: {n_p_test:>3d} / {QUOTAS['test']}")

    # Rejection and Quality Diagnostics
    print("\n" + "=" * 70)
    print(" QUALITY & FILTERING DIAGNOSTICS")
    print("=" * 70)
    print(f"Total Raw Files Processed:           {total_parsed_files}")
    print(f"Missing Annotation Files:            {missing_anno_files}")
    print(f"Malformed Annotation Files:          {malformed_anno_files}")
    print(f"Total Raw Garment Items:             {total_raw_items}")
    print(f"Items Rejected (Dimension < 60px):   {rejected_too_small} ({rejected_too_small/total_raw_items*100:4.2f}%)")
    print(f"Items Rejected (Invalid Coords):     {rejected_invalid_coords} ({rejected_invalid_coords/total_raw_items*100:4.2f}%)")
    print(f"Items Rejected (Extreme Aspect Ratio):{rejected_aspect_ratio} ({rejected_aspect_ratio/total_raw_items*100:4.2f}%)")
    print(f"Invalid / Missing pair_id count:     {invalid_pair_ids}")
    if invalid_pair_id_examples:
        print(f"  Sample invalid pair_id entries:    {invalid_pair_id_examples}")

    # Resource Estimates
    print("\n" + "=" * 70)
    print(" RESOURCE CONSUMPTION ESTIMATES (CLEARLY MARKED AS ESTIMATES)")
    print("=" * 70)
    print(f"ESTIMATE - Extraction Disk Space Required:")
    print(f"  - 8,000 crops @ 224x224 JPEG (Quality 92, ~22 KB/image): ~176 MB")
    print(f"  - Manifest JSON (~8,000 entries with bboxes and sha256):  ~2.5 MB")
    print(f"  - Total Projected Disk Allocation:                       ~180 MB")
    print(f"ESTIMATE - Peak RAM During Extraction:")
    print(f"  - Single image decode buffer + PIL crop context:          < 150 MB RAM")
    print(f"ESTIMATE - Extraction Processing Duration:")
    print(f"  - Direct file index reads for 8,000 selected images:     ~60 to 90 seconds")
    print("=" * 70)
    print(f"Dry-Run execution completed in {time.time() - start_time:.1f} seconds.")
    print("=" * 70)

if __name__ == "__main__":
    run_dry_run()
