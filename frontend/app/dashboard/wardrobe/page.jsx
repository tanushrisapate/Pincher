"use client";

import { useState, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Shirt,
  Search,
  Plus,
  Trash2,
  Sparkles,
  ArrowRight,
  Filter,
  Tag,
  Calendar,
} from "lucide-react";
import Link from "next/link";

const CATEGORIES = [
  { id: "all", label: "All" },
  { id: "tops", label: "Tops" },
  { id: "bottoms", label: "Bottoms" },
  { id: "outerwear", label: "Outerwear" },
  { id: "dresses", label: "Dresses" },
];

function computeCategoryCounts(list) {
  const counts = { all: list.length, tops: 0, bottoms: 0, outerwear: 0, dresses: 0 };
  for (const item of list) {
    const cat = (item.category || "").toLowerCase();
    if (cat in counts) counts[cat] += 1;
  }
  return counts;
}

export default function WardrobePage() {
  const [items, setItems] = useState([]);
  const [categoryCounts, setCategoryCounts] = useState({ all: 0, tops: 0, bottoms: 0, outerwear: 0, dresses: 0 });
  const [isLoading, setIsLoading] = useState(true);
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [searchTerm, setSearchTerm] = useState("");
  const [deleteId, setDeleteId] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const fetchItems = useCallback(async () => {
    try {
      setIsLoading(true);
      const queryParams = new URLSearchParams();
      if (selectedCategory !== "all") queryParams.set("category", selectedCategory);
      if (searchTerm.trim()) queryParams.set("search", searchTerm.trim());

      const res = await fetch(`/api/wardrobe?${queryParams.toString()}`);
      if (res.ok) {
        const data = await res.json();
        const fetched = data.items || [];
        setItems(fetched);
        if (selectedCategory === "all" && !searchTerm.trim()) {
          setCategoryCounts(computeCategoryCounts(fetched));
        }
      }
    } catch (err) {
      console.error("Failed to load wardrobe:", err);
    } finally {
      setIsLoading(false);
    }
  }, [selectedCategory, searchTerm]);

  useEffect(() => {
    fetch("/api/wardrobe")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.items) setCategoryCounts(computeCategoryCounts(d.items));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetchItems();
  }, [fetchItems]);

  const handleDelete = async (id) => {
    try {
      setIsDeleting(true);
      const deletedItem = items.find((item) => item.id === id);
      const res = await fetch(`/api/wardrobe/${id}`, {
        method: "DELETE",
      });
      if (res.ok) {
        setItems((prev) => prev.filter((item) => item.id !== id));
        if (deletedItem) {
          const cat = (deletedItem.category || "").toLowerCase();
          setCategoryCounts((prev) => ({
            ...prev,
            all: Math.max(0, prev.all - 1),
            ...(cat in prev ? { [cat]: Math.max(0, prev[cat] - 1) } : {}),
          }));
        }
        setDeleteId(null);
      }
    } catch (err) {
      console.error("Failed to delete item:", err);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-[#1C1917] relative pb-24">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-serif font-bold tracking-tight text-[#1C1917]">
              Your Wardrobe
            </h1>
            <p className="text-xs sm:text-sm text-[#78716C] mt-1">
              {categoryCounts.all} {categoryCounts.all === 1 ? "piece" : "pieces"} in your curated closet
            </p>
          </div>

          <Link
            href="/dashboard/upload"
            className="inline-flex items-center justify-center gap-2 bg-[#B8860B] hover:bg-[#8C6212] text-white px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition-all shadow-xs"
          >
            <Plus size={16} />
            Add Garment
          </Link>
        </div>

        {/* Filters & Search */}
        <div className="bg-white border border-[#EAE7E0] rounded-2xl p-4 shadow-2xs space-y-3">
          <div className="relative max-w-md">
            <Search
              className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#A8A29E]"
              size={16}
            />
            <input
              type="text"
              placeholder="Search garments by name, color, type..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full bg-[#FAF9F6] border border-[#EAE7E0] rounded-xl py-2 pl-9 pr-4 text-xs sm:text-sm outline-none focus:ring-2 focus:ring-[#B8860B]/30 focus:border-[#B8860B] transition-all"
            />
          </div>

          {/* Category Filter Pills with Item Counts */}
          <div className="flex flex-wrap gap-2 overflow-x-auto pb-0.5 custom-scrollbar">
            {CATEGORIES.map((cat) => {
              const active = selectedCategory === cat.id;
              const count = categoryCounts[cat.id] ?? 0;
              return (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all ${
                    active
                      ? "bg-[#1C1917] text-white shadow-xs"
                      : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0] hover:border-[#B8860B] hover:text-[#1C1917]"
                  }`}
                >
                  <span>{cat.label}</span>
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      active ? "bg-white/20 text-white" : "bg-white text-[#78716C] border border-[#EAE7E0]"
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Loading Skeleton */}
        {isLoading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
            {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
              <div
                key={n}
                className="bg-white rounded-2xl p-3 border border-[#EAE7E0] animate-pulse space-y-2.5"
              >
                <div className="w-full aspect-[3/4] bg-[#FAF9F6] rounded-xl" />
                <div className="h-3.5 bg-stone-200/70 rounded w-3/4" />
                <div className="h-2.5 bg-stone-100 rounded w-1/2" />
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          /* Empty State */
          <motion.div
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            className="bg-white rounded-2xl p-8 md:p-12 text-center border border-[#EAE7E0] shadow-2xs flex flex-col items-center max-w-lg mx-auto my-8"
          >
            <div className="w-16 h-16 bg-[#B8860B]/10 rounded-full flex items-center justify-center text-[#B8860B] mb-4">
              <Shirt size={32} />
            </div>
            <h2 className="text-xl font-bold mb-1.5">No clothing items found</h2>
            <p className="text-[#57534E] mb-6 max-w-sm text-xs sm:text-sm">
              {searchTerm || selectedCategory !== "all"
                ? "No pieces match your search or category filter. Try selecting 'All'."
                : "Your digital wardrobe is empty. Add your shirts, trousers, jackets, and dresses to start getting outfit recommendations!"}
            </p>

            <Link
              href="/dashboard/upload"
              className="inline-flex items-center justify-center gap-2 bg-[#B8860B] hover:bg-[#8C6212] text-white px-6 py-2.5 rounded-xl font-semibold text-sm transition-all shadow-xs"
            >
              <Plus size={16} />
              Add Your First Item
            </Link>
          </motion.div>
        ) : (
          /* Live Wardrobe Items Grid */
          <motion.div
            layout
            className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4"
          >
            <AnimatePresence>
              {items.map((item) => (
                <motion.div
                  layout
                  key={item.id}
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  className="bg-white rounded-2xl overflow-hidden border border-[#EAE7E0] shadow-2xs hover:shadow-md hover:border-[#D4AF37]/60 transition-all group flex flex-col"
                >
                  {/* Consistent 3:4 Image Frame */}
                  <div className="relative aspect-[3/4] w-full bg-[#FAF9F6] p-3 flex items-center justify-center overflow-hidden border-b border-[#F2EFE9]">
                    <img
                      src={item.image_url}
                      alt={item.name}
                      className="max-h-full max-w-full object-contain group-hover:scale-105 transition-transform duration-300"
                    />

                    {/* Clean Category Tag */}
                    <span className="absolute top-2.5 left-2.5 px-2.5 py-0.5 bg-white/95 backdrop-blur-xs border border-[#EAE7E0] rounded-full text-[10px] font-semibold text-[#1C1917] shadow-2xs capitalize tracking-wide">
                      {item.category}
                    </span>

                    {/* Delete Trigger */}
                    <button
                      onClick={() => setDeleteId(item.id)}
                      title="Delete item"
                      className="absolute top-2.5 right-2.5 p-1.5 bg-white/95 hover:bg-red-50 border border-[#EAE7E0] text-[#A8A29E] hover:text-red-600 rounded-full transition-colors shadow-2xs opacity-0 group-hover:opacity-100"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>

                  {/* Item Details */}
                  <div className="p-3 flex-1 flex flex-col justify-between">
                    <div>
                      <h3 className="font-semibold text-xs text-[#1C1917] truncate" title={item.name}>
                        {item.name}
                      </h3>
                      {item.subcategory && (
                        <p className="text-[11px] text-[#A8A29E] capitalize truncate mt-0.5">
                          {item.subcategory}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center justify-between pt-2.5 mt-2.5 border-t border-[#F2EFE9] text-[11px]">
                      {/* Dominant Color Swatch Dot */}
                      <span className="inline-flex items-center gap-1.5 text-[#57534E] font-medium truncate">
                        <span
                          className="w-3 h-3 rounded-full border border-black/15 shrink-0 shadow-2xs"
                          style={{ backgroundColor: item.color_hex || "#111111" }}
                        />
                        <span className="truncate">{item.color_name || "Color"}</span>
                      </span>

                      {/* Season Badge */}
                      <span className="text-[#8C6212] font-semibold capitalize bg-[#FAF9F6] border border-[#E8DCC0] px-2 py-0.5 rounded-full text-[10px] shrink-0">
                        {item.season || "All"}
                      </span>
                    </div>
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          </motion.div>
        )}
      </div>

      {/* Delete Confirmation Modal */}
      <AnimatePresence>
        {deleteId && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs">
            <motion.div
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.9, opacity: 0 }}
              className="bg-white rounded-2xl p-6 max-w-sm w-full shadow-2xl border border-[#E7E5E4] space-y-4"
            >
              <h3 className="text-lg font-bold text-[#1C1917]">Remove clothing item?</h3>
              <p className="text-sm text-[#57534E]">
                This will permanently delete this piece from your wardrobe and recommendation pool.
              </p>
              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setDeleteId(null)}
                  disabled={isDeleting}
                  className="px-4 py-2 rounded-xl text-sm font-semibold border border-[#E7E5E4] text-[#57534E] hover:bg-gray-50 transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(deleteId)}
                  disabled={isDeleting}
                  className="px-4 py-2 rounded-xl text-sm font-semibold bg-red-600 hover:bg-red-700 text-white transition-colors"
                >
                  {isDeleting ? "Deleting..." : "Delete Piece"}
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Floating Add Button */}
      <Link
        href="/dashboard/upload"
        title="Add Clothing Piece"
        className="fixed bottom-6 right-6 bg-[#B8860B] text-white p-4 rounded-full shadow-[0_4px_25px_rgba(184,134,11,0.4)] hover:bg-[#8C6212] hover:scale-105 transition-all z-40 flex items-center justify-center"
      >
        <Plus size={26} />
      </Link>
    </div>
  );
}
