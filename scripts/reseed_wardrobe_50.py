import os
import sys
import io
import base64
from pathlib import Path
import numpy as np
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.core.database import get_db_cursor

PALETTE = [
    {"name": "Jet Black", "hex": "#111111", "rgb": (17, 17, 17)},
    {"name": "Charcoal Black", "hex": "#27272A", "rgb": (39, 39, 42)},
    {"name": "Slate Grey", "hex": "#64748B", "rgb": (100, 116, 139)},
    {"name": "Pure White", "hex": "#FFFFFF", "rgb": (255, 255, 255)},
    {"name": "Ivory / Off-White", "hex": "#F8FAFC", "rgb": (248, 250, 252)},
    {"name": "Cream / Beige", "hex": "#F5EBE0", "rgb": (245, 235, 224)},
    {"name": "Camel / Tan", "hex": "#C19A6B", "rgb": (193, 154, 107)},
    {"name": "Saddle Brown", "hex": "#8B4513", "rgb": (139, 69, 19)},
    {"name": "Dark Goldenrod", "hex": "#B8860B", "rgb": (184, 134, 11)},
    {"name": "Champagne Gold", "hex": "#D4AF37", "rgb": (212, 175, 55)},
    {"name": "Navy Blue", "hex": "#1E293B", "rgb": (30, 41, 59)},
    {"name": "Royal Midnight Blue", "hex": "#1E3A8A", "rgb": (30, 58, 138)},
    {"name": "Denim Blue", "hex": "#3B82F6", "rgb": (59, 130, 246)},
    {"name": "Burgundy / Wine", "hex": "#722F37", "rgb": (114, 47, 55)},
    {"name": "Ruby Crimson", "hex": "#DC2626", "rgb": (220, 38, 38)},
    {"name": "Emerald Forest Green", "hex": "#15803D", "rgb": (21, 128, 61)},
    {"name": "Olive Green", "hex": "#556B2F", "rgb": (85, 107, 47)},
    {"name": "Sage Green", "hex": "#84A98C", "rgb": (132, 169, 140)},
    {"name": "Dusty Rose / Pink", "hex": "#DB2777", "rgb": (219, 39, 119)},
    {"name": "Lilac / Lavender", "hex": "#A855F7", "rgb": (168, 85, 247)},
]

ITEM_TEMPLATES = {
    "tops": [
        ("Cashmere Knit Sweater", "sweater", "winter", "casual"),
        ("Cotton Poplin Dress Shirt", "shirt", "all", "formal"),
        ("Ribbed Turtleneck Pullover", "turtleneck", "winter", "work"),
        ("Relaxed Crewneck Tee", "t-shirt", "summer", "casual"),
        ("Silk Button Blouse", "blouse", "spring", "work"),
        ("Linen Camp Collar Shirt", "shirt", "summer", "casual"),
        ("Merino Wool Cardigan", "cardigan", "autumn", "casual"),
        ("Classic Oxford Button-Down", "shirt", "all", "work"),
        ("Structured Polo Shirt", "polo", "summer", "casual"),
        ("Heavyweight Fleece Hoodie", "hoodie", "winter", "casual"),
    ],
    "bottoms": [
        ("Tailored Wool Trousers", "trousers", "all", "formal"),
        ("Airy Linen Pants", "pants", "summer", "casual"),
        ("Classic Straight Selvedge Denim", "jeans", "all", "casual"),
        ("Pleated Chino Trousers", "chinos", "spring", "work"),
        ("High-Rise Wide-Leg Pants", "trousers", "autumn", "work"),
        ("Slim-Fit Raw Denim Jeans", "jeans", "all", "casual"),
        ("Tailored Wool Bermuda Shorts", "shorts", "summer", "casual"),
        ("Relaxed Drawstring Trousers", "trousers", "all", "casual"),
        ("Cropped Crepe Trousers", "trousers", "spring", "work"),
        ("Minimalist Stretch Chinos", "chinos", "all", "daily"),
    ],
    "dresses": [
        ("Silk Bias-Cut Slip Dress", "slip dress", "summer", "date night"),
        ("Pleated A-Line Midi Dress", "midi dress", "spring", "work"),
        ("Merino Wool Knit Wrap Dress", "wrap dress", "winter", "work"),
        ("Sleeveless Cocktail Dress", "cocktail dress", "all", "party"),
        ("Linen Tiered Shirt Dress", "shirt dress", "summer", "casual"),
        ("Structured Crepe Blazer Dress", "blazer dress", "autumn", "formal"),
        ("Maxi Ribbed Column Dress", "maxi dress", "all", "casual"),
        ("Square-Neck Evening Gown", "evening gown", "all", "formal event"),
        ("Belted Safari Midi Dress", "midi dress", "summer", "casual"),
        ("Double-Breasted Tuxedo Dress", "tuxedo dress", "winter", "formal event"),
    ],
    "outerwear": [
        ("Double-Breasted Cashmere Coat", "overcoat", "winter", "formal"),
        ("Classic Water-Repellent Trench Coat", "trench", "spring", "work"),
        ("Structured Tailored Wool Blazer", "blazer", "all", "work"),
        ("Shearling Aviator Jacket", "jacket", "winter", "casual"),
        ("Minimalist Overcoat with Peak Lapels", "overcoat", "winter", "formal"),
        ("Belted Heritage Trench Coat", "trench", "autumn", "daily"),
        ("Quilted Down Puffer Jacket", "puffer", "winter", "outdoor"),
        ("Minimalist Harrington Jacket", "jacket", "spring", "casual"),
        ("Cashmere Belted Wrap Coat", "coat", "winter", "formal"),
        ("Single-Breasted Wool Blazer", "blazer", "autumn", "work"),
    ],
}


def extract_color(img: Image.Image):
    """Sample the central region of the garment image and match with PALETTE."""
    rgb_img = img.convert("RGB")
    w, h = rgb_img.size
    # Crop central 60% to avoid pad borders
    crop_box = (int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8))
    cropped = rgb_img.crop(crop_box)
    
    # Resize small to average colors
    small = cropped.resize((20, 20), Image.Resampling.BOX)
    arr = np.array(small).reshape(-1, 3)
    
    # Filter out gray padding around (128, 128, 128) if any
    mask = ~((arr[:, 0] > 115) & (arr[:, 0] < 140) & 
             (arr[:, 1] > 115) & (arr[:, 1] < 140) & 
             (arr[:, 2] > 115) & (arr[:, 2] < 140))
    if np.sum(mask) > 10:
        valid_pixels = arr[mask]
    else:
        valid_pixels = arr
        
    median_rgb = np.median(valid_pixels, axis=0)

    # Find nearest palette color (Euclidean distance)
    best_dist = float("inf")
    best_color = PALETTE[0]
    for p in PALETTE:
        d = np.sum((median_rgb - np.array(p["rgb"])) ** 2)
        if d < best_dist:
            best_dist = d
            best_color = p

    return best_color["name"], best_color["hex"]


def reseed_wardrobe():
    print("=" * 70)
    print(" RESEEDING PINCHER WARDROBE: 50 ITEMS PER CATEGORY")
    print(" Categories: tops, dresses, bottoms, outerwear (Total: 200 items)")
    print("=" * 70)

    val_dir = BASE_DIR / "dataset" / "val"
    categories = ["tops", "dresses", "bottoms", "outerwear"]
    target_count = 50

    # 1. Clear existing wardrobe items and dependent outfit collections
    with get_db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM outfit_collections;")
        cur.execute("DELETE FROM wardrobe_items;")
        print("Existing wardrobe items and outfits cleared from PostgreSQL.")

    # 2. Iterate each category and insert exactly 50 items
    inserted_total = 0
    with get_db_cursor(commit=True) as cur:
        for cat in categories:
            cat_dir = val_dir / cat
            all_imgs = sorted(list(cat_dir.glob("*.jpg")) + list(cat_dir.glob("*.png")))
            selected_imgs = all_imgs[:target_count]
            print(f"\nProcessing {len(selected_imgs)} items for category: '{cat}'...")

            templates = ITEM_TEMPLATES[cat]

            for i, img_path in enumerate(selected_imgs):
                with open(img_path, "rb") as f:
                    raw_bytes = f.read()

                # Base64 data URL
                b64_url = f"data:image/jpeg;base64,{base64.b64encode(raw_bytes).decode('utf-8')}"

                # Extract dominant color
                with Image.open(io.BytesIO(raw_bytes)) as pil_img:
                    color_name, color_hex = extract_color(pil_img)

                # Name & attributes
                tmpl = templates[i % len(templates)]
                item_name = f"{color_name} {tmpl[0]}"
                subcategory = tmpl[1]
                season = tmpl[2]
                occasion = tmpl[3]

                cur.execute(
                    """
                    INSERT INTO wardrobe_items (
                        user_id, name, category, subcategory, color_hex, color_name, season, occasion, image_url
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (1, item_name, cat, subcategory, color_hex, color_name, season, occasion, b64_url),
                )
                inserted_total += 1

            print(f"  -> Added {len(selected_imgs)} items for {cat}.")

    print("\n" + "=" * 70)
    print(f" SUCCESS: Inserted {inserted_total} wardrobe items in total.")
    print("=" * 70)

    # 3. Verify counts in DB
    with get_db_cursor() as cur:
        cur.execute("SELECT category, COUNT(*) as count FROM wardrobe_items GROUP BY category ORDER BY category;")
        counts = cur.fetchall()
        print("\nVerified Database Counts:")
        for r in counts:
            print(f"  - {r['category']}: {r['count']} items")

        cur.execute("SELECT COUNT(*) as total FROM wardrobe_items;")
        print(f"  - TOTAL: {cur.fetchone()['total']} items")


if __name__ == "__main__":
    reseed_wardrobe()
