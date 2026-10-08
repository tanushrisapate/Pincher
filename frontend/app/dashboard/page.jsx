"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { useAuth } from "@/app/context/AuthContext";
import { useWeather } from "@/app/context/WeatherContext";
import {
  Sparkles,
  Plus,
  ArrowRight,
  Droplets,
  Wind,
  MapPin,
  RefreshCw,
  Camera,
  Shirt,
  Bookmark,
} from "lucide-react";

const WEATHER_STATUS_LABELS = {
  denied: "Location permission denied",
  "position-unavailable": "Location service unavailable",
  timeout: "Location request timed out",
  unavailable: "Location unavailable",
  "weather-unavailable": "Weather service unavailable",
  "backend-unavailable": "Backend unavailable",
};

export default function DashboardHome() {
  const { user } = useAuth();
  const { weather, status: weatherStatus, message: weatherMessage, refresh: refreshWeather } = useWeather();
  const weatherStatusLabel = WEATHER_STATUS_LABELS[weatherStatus] || "Weather unavailable";
  const [greeting, setGreeting] = useState("Good afternoon");
  const [wardrobeItems, setWardrobeItems] = useState([]);
  const [savedCount, setSavedCount] = useState(0);
  const [loading, setLoading] = useState(true);

  // Time-of-day greeting
  useEffect(() => {
    const hour = new Date().getHours();
    if (hour < 12) setGreeting("Good morning");
    else if (hour < 18) setGreeting("Good afternoon");
    else setGreeting("Good evening");
  }, []);

  // Fetch live wardrobe data
  useEffect(() => {
    async function loadDashboardData() {
      try {
        const wardrobePromise = fetch("/api/wardrobe")
          .then((r) => (r.ok ? r.json() : { success: false, items: [] }))
          .then((d) => (d.success && Array.isArray(d.items) ? d.items : []))
          .catch(() => []);

        const outfitsPromise = fetch("/api/outfits/saved")
          .then((r) => (r.ok ? r.json() : { success: false, outfits: [] }))
          .then((d) => (d.success && Array.isArray(d.outfits) ? d.outfits : []))
          .catch(() => []);

        const [items, savedOutfits] = await Promise.all([
          wardrobePromise,
          outfitsPromise,
        ]);

        if (Array.isArray(items)) setWardrobeItems(items);
        if (Array.isArray(savedOutfits)) setSavedCount(savedOutfits.length);
      } catch (err) {
        console.warn("Dashboard data load error:", err);
      } finally {
        setLoading(false);
      }
    }

    loadDashboardData();
  }, []);

  const firstName = user?.name ? user.name.split(" ")[0] : "there";
  const totalItemCount = wardrobeItems.length;
  const displayPreviews = wardrobeItems.slice(0, 8);
  const remainingCount = totalItemCount > 8 ? totalItemCount - 8 : 0;

  // Real items for today's preview if present in user wardrobe
  const topItem = wardrobeItems.find((i) => i.category === "tops");
  const bottomItem = wardrobeItems.find((i) => i.category === "bottoms");
  const outerwearItem = wardrobeItems.find((i) => i.category === "outerwear");
  const dressItem = wardrobeItems.find((i) => i.category === "dresses");
  const realLookPieces = [topItem, bottomItem, outerwearItem, dressItem].filter(Boolean);

  return (
    <div className="space-y-5 pb-8">
      {/* 1. Greeting Header & Action Buttons */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#111111]">
            {greeting}, {firstName}
          </h1>
          <p className="text-xs sm:text-sm text-[#737373] mt-1">
            Ready to style your outfits?
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <Link
            href="/dashboard/recommendations"
            className="bg-[#A86E18] hover:bg-[#925f14] text-white px-4 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-2xs"
          >
            <Sparkles size={13} />
            <span>Get Outfit for Today</span>
          </Link>

          <Link
            href="/dashboard/upload"
            className="bg-white hover:bg-stone-50 border border-[#E5E5E5] text-[#111111] px-3.5 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-2xs"
          >
            <Plus size={14} />
            <span>Add Garment</span>
          </Link>
        </div>
      </div>

      {/* 2. Weather Bar Card */}
      <div className="bg-white border border-[#EEEEEE] rounded-2xl p-4 sm:px-6 sm:py-4 flex flex-col gap-3 shadow-2xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          {/* Weather condition */}
          <div className="flex items-center gap-3">
            <span className="text-2xl" aria-hidden="true">{weather?.icon || (weatherStatus.startsWith("loading") ? "…" : "☁️")}</span>
            <div>
              <span className="text-[10px] text-[#737373] block leading-none mb-1 font-medium">
                Today
              </span>
              <div className="flex items-baseline gap-1.5">
                <span className="text-lg font-bold text-[#111111]">
                  {weather ? `${Math.round(weather.temperature)}°C` : "—"}
                </span>
                <span className="text-xs text-[#737373]">
                  {weather?.condition || (weatherStatus.startsWith("loading") ? weatherMessage : weatherStatusLabel)}
                </span>
              </div>
            </div>
          </div>

          <div className="hidden sm:block h-7 w-px bg-[#EEEEEE]" />

          {/* Humidity */}
          <div className="flex items-center gap-2 text-xs text-[#525252] font-medium">
            <Droplets size={15} className="text-[#737373]" />
            <span>Humidity {weather ? `${weather.humidity}%` : "—"}</span>
          </div>

          <div className="hidden sm:block h-7 w-px bg-[#EEEEEE]" />

          {/* Wind */}
          <div className="flex items-center gap-2 text-xs text-[#525252] font-medium">
            <Wind size={15} className="text-[#737373]" />
            <span>Wind {weather ? `${weather.wind_speed} km/h` : "—"}</span>
          </div>

          <div className="hidden sm:block h-7 w-px bg-[#EEEEEE]" />

          {/* Current location */}
          <div className="flex items-center gap-1 text-xs font-semibold text-[#111111]" title={weather ? [weather.region, weather.country].filter(Boolean).join(", ") : weatherMessage}>
            <MapPin size={14} className="text-[#737373]" />
            <span>{weather ? (weather.locality || weather.city || "Local area") : (weatherStatus === "loading-location" ? "Finding location…" : weatherStatus === "loading-weather" ? "Loading weather…" : weatherStatusLabel)}</span>
            {weatherStatus !== "ready" && (
              <button
                type="button"
                onClick={refreshWeather}
                disabled={weatherStatus.startsWith("loading")}
                className="ml-1 inline-flex items-center gap-1 text-[#A86E18] hover:underline"
                aria-label="Retry location and weather"
                title={weatherMessage || "Retry weather lookup"}
              >
                <RefreshCw size={12} className={weatherStatus.startsWith("loading") ? "animate-spin" : ""} />
                <span>{weatherStatus.startsWith("loading") ? "Loading" : "Retry"}</span>
              </button>
            )}
          </div>
        </div>
        {weatherStatus === "ready" && (
          <p className="text-[10px] text-[#A8A29E] text-right">
            Weather by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">Open-Meteo</a>
            {" · Location "}
            <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
              {weather.location_attribution || "© OpenStreetMap contributors"}
            </a>
          </p>
        )}
      </div>

      {/* 3. Your Wardrobe Card */}
      <div className="bg-white border border-[#EEEEEE] rounded-2xl p-5 sm:p-6 shadow-2xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-[#111111]">
              Your Wardrobe
            </h2>
            <p className="text-xs text-[#737373] mt-0.5">
              {totalItemCount} {totalItemCount === 1 ? "item" : "items"}
            </p>
          </div>
          <Link
            href="/dashboard/wardrobe"
            className="text-xs font-semibold text-[#A86E18] hover:underline flex items-center gap-1 transition-colors"
          >
            <span>View Wardrobe</span>
            <ArrowRight size={13} />
          </Link>
        </div>

        {loading ? (
          <div className="grid grid-cols-4 sm:grid-cols-8 gap-2.5">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="aspect-square rounded-xl bg-stone-100 animate-pulse" />
            ))}
          </div>
        ) : totalItemCount > 0 ? (
          <div className="grid grid-cols-4 sm:grid-cols-9 gap-2.5">
            {displayPreviews.map((item) => (
              <div
                key={item.id}
                className="aspect-square rounded-xl bg-[#F6F6F5] p-2 flex items-center justify-center overflow-hidden border border-[#EEEEEE]/60 group"
                title={item.name}
              >
                <img
                  src={item.image_url}
                  alt={item.name}
                  className="max-h-full max-w-full object-contain group-hover:scale-105 transition-transform duration-200"
                />
              </div>
            ))}

            {remainingCount > 0 && (
              <Link
                href="/dashboard/wardrobe"
                className="aspect-square rounded-xl bg-[#FDFBF7] border border-[#E8DCC0]/60 flex items-center justify-center text-[#A86E18] font-bold text-sm hover:bg-[#FAF4E5] transition-colors"
              >
                +{remainingCount}
              </Link>
            )}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-[#E5E5E5] p-6 text-center bg-[#FAFAFA]">
            <p className="text-xs text-[#737373] mb-3">
              No garments in your wardrobe yet. Add tops, bottoms, outerwear, or dresses to start.
            </p>
            <Link
              href="/dashboard/upload"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#A86E18] text-white rounded-lg text-xs font-semibold hover:bg-[#925f14] transition-colors"
            >
              <Plus size={13} />
              <span>Add Your First Garment</span>
            </Link>
          </div>
        )}
      </div>

      {/* 4. Outfit Recommendation CTA Card */}
      <div className="bg-white border border-[#EEEEEE] rounded-2xl p-5 sm:p-6 shadow-2xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-[#111111]">
              Today's Outfit
            </h2>
            <p className="text-xs text-[#737373] mt-0.5">
              Personalized styling based on your wardrobe and local weather.
            </p>
          </div>
          <Link
            href="/dashboard/recommendations"
            className="text-xs font-semibold text-[#A86E18] hover:underline flex items-center gap-1 transition-colors"
          >
            <span>Generate Outfit</span>
            <ArrowRight size={13} />
          </Link>
        </div>

        {realLookPieces.length > 0 ? (
          <div className="bg-[#F9F9F8] border border-[#EEEEEE] rounded-xl p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="flex flex-wrap gap-2 sm:gap-3 flex-1">
              {realLookPieces.map((piece) => (
                <div
                  key={piece.id}
                  className="w-20 h-24 rounded-lg bg-white border border-stone-200 p-2 flex flex-col items-center justify-center overflow-hidden"
                  title={`${piece.name} (${piece.category})`}
                >
                  <img
                    src={piece.image_url}
                    alt={piece.name}
                    className="max-h-16 max-w-full object-contain"
                  />
                  <span className="text-[10px] text-[#737373] truncate w-full text-center mt-1">
                    {piece.name}
                  </span>
                </div>
              ))}
            </div>

            <div className="md:w-64 shrink-0 flex flex-col justify-center">
              <h3 className="text-sm font-bold text-[#111111]">
                Wardrobe Ready
              </h3>
              <p className="text-xs text-[#737373] mt-1 mb-4">
                You have {totalItemCount} garments ready to be styled for today's weather.
              </p>
              <div>
                <Link
                  href="/dashboard/recommendations"
                  className="bg-[#A86E18] hover:bg-[#925f14] text-white px-4 py-2 rounded-lg text-xs font-semibold inline-block transition-colors shadow-2xs"
                >
                  Get Recommendation
                </Link>
              </div>
            </div>
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-[#E5E5E5] p-6 text-center bg-[#FAFAFA]">
            <p className="text-xs text-[#737373] mb-3">
              Generate AI outfit recommendations based on the current weather and your wardrobe.
            </p>
            <Link
              href="/dashboard/recommendations"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#A86E18] text-white rounded-lg text-xs font-semibold hover:bg-[#925f14] transition-colors"
            >
              <Sparkles size={13} />
              <span>Open Outfit Stylist</span>
            </Link>
          </div>
        )}
      </div>

      {/* 5. Bottom Row: Quick Actions & Live Activity */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {/* Quick Actions (2 Cols) */}
        <div className="md:col-span-2 bg-white border border-[#EEEEEE] rounded-2xl p-5 shadow-2xs">
          <h3 className="text-xs font-bold text-[#111111] mb-4">
            Quick Actions
          </h3>
          <div className="grid grid-cols-3 gap-3 sm:gap-4">
            <Link href="/dashboard/upload" className="flex flex-col items-center gap-2 group">
              <div className="w-12 h-12 rounded-xl border border-[#E5E5E5] bg-white flex items-center justify-center text-[#A86E18] group-hover:border-[#A86E18] transition-colors shadow-2xs">
                <Camera size={18} />
              </div>
              <span className="text-[11px] text-[#525252] text-center font-medium">
                Add Garment
              </span>
            </Link>

            <Link href="/dashboard/wardrobe" className="flex flex-col items-center gap-2 group">
              <div className="w-12 h-12 rounded-xl border border-[#E5E5E5] bg-white flex items-center justify-center text-[#A86E18] group-hover:border-[#A86E18] transition-colors shadow-2xs">
                <Shirt size={18} />
              </div>
              <span className="text-[11px] text-[#525252] text-center font-medium">
                View Wardrobe
              </span>
            </Link>

            <Link href="/dashboard/saved" className="flex flex-col items-center gap-2 group">
              <div className="w-12 h-12 rounded-xl border border-[#E5E5E5] bg-white flex items-center justify-center text-[#A86E18] group-hover:border-[#A86E18] transition-colors shadow-2xs">
                <Bookmark size={18} />
              </div>
              <span className="text-[11px] text-[#525252] text-center font-medium">
                Saved Outfits
              </span>
            </Link>
          </div>
        </div>

        {/* Real Activity (1 Col) */}
        <div className="md:col-span-1 bg-white border border-[#EEEEEE] rounded-2xl p-5 shadow-2xs flex flex-col justify-between">
          <h3 className="text-xs font-bold text-[#111111] mb-3">
            Wardrobe Summary
          </h3>
          <div className="space-y-2.5 divide-y divide-[#F5F5F4]">
            <div className="flex items-center justify-between text-xs pt-1">
              <span className="text-[#737373]">Wardrobe items</span>
              <span className="font-bold text-[#111111]">{totalItemCount}</span>
            </div>
            <div className="flex items-center justify-between text-xs pt-2.5">
              <span className="text-[#737373]">Saved outfits</span>
              <span className="font-bold text-[#111111]">{savedCount}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
