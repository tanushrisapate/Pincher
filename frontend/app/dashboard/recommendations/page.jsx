"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import Link from "next/link";
import { useAuth } from "@/app/context/AuthContext";
import { useWeather } from "@/app/context/WeatherContext";
import {
  Sparkles,
  Bookmark,
  Check,
  RefreshCw,
  Sun,
  Snowflake,
  Flame,
  CloudRain,
  ChevronDown,
  ChevronUp,
  Upload,
  Shirt,
  Search
} from "lucide-react";

const WEEKDAYS = [
  { id: "monday", label: "Mon", full: "Monday" },
  { id: "tuesday", label: "Tue", full: "Tuesday" },
  { id: "wednesday", label: "Wed", full: "Wednesday" },
  { id: "thursday", label: "Thu", full: "Thursday" },
  { id: "friday", label: "Fri", full: "Friday" },
  { id: "saturday", label: "Sat", full: "Saturday" },
  { id: "sunday", label: "Sun", full: "Sunday" },
];

const OCCASIONS = [
  { id: "casual", label: "Casual" },
  { id: "formal", label: "Work" },
  { id: "party", label: "Evening" },
  { id: "date", label: "Date" },
  { id: "outdoor", label: "Outdoor" },
];

const WEATHER_PRESETS = [
  { label: "Winter", temp: 8, cond: "Cold", icon: Snowflake },
  { label: "Rain", temp: 18, cond: "Rainy", icon: CloudRain },
  { label: "Autumn", temp: 16, cond: "Breezy", icon: Sun },
  { label: "Spring", temp: 22, cond: "Pleasant", icon: Sun },
  { label: "Summer", temp: 32, cond: "Sunny", icon: Flame },
];

const VIBE_CHIPS = [
  "College",
  "Office",
  "Casual",
  "Party",
  "Rainy Day",
];

function getOutfitPieces(outfit) {
  if (!outfit) return [];
  const pieces = [];
  if (outfit.top) pieces.push({ slot: "Top", item: outfit.top });
  if (outfit.bottom) pieces.push({ slot: "Bottom", item: outfit.bottom });
  if (outfit.dress) pieces.push({ slot: "Dress", item: outfit.dress });
  if (outfit.outerwear) pieces.push({ slot: "Outerwear", item: outfit.outerwear });
  if (outfit.shoes) pieces.push({ slot: "Shoes", item: outfit.shoes });
  if (Array.isArray(outfit.accessories)) {
    outfit.accessories.forEach((acc, idx) => {
      if (acc) pieces.push({ slot: idx === 0 ? "Accessory" : `Accessory ${idx + 1}`, item: acc });
    });
  }
  return pieces;
}

export default function RecommendationsPage() {
  const { user } = useAuth();
  const { weather, coordinates, status: liveWeatherStatus, message: liveWeatherMessage, refresh: refreshWeather } = useWeather();
  const [selectedDay, setSelectedDay] = useState(
    new Date().toLocaleDateString("en-US", { weekday: "long" }).toLowerCase()
  );
  const [occasion, setOccasion] = useState("casual");
  const [stylePrompt, setStylePrompt] = useState("");
  const [temperature, setTemperature] = useState(null);
  const [weatherCondition, setWeatherCondition] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [, setActiveEngine] = useState(null);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [savedOutfitIds, setSavedOutfitIds] = useState(new Set());
  const [saveLoadingId, setSaveLoadingId] = useState(null);
  const [wardrobeCount, setWardrobeCount] = useState(0);
  const [wardrobeItemsCache, setWardrobeItemsCache] = useState([]);
  const [showAdvancedWeather, setShowAdvancedWeather] = useState(false);
  const [userPrefs, setUserPrefs] = useState(null);
  const [contextReady, setContextReady] = useState(false);
  const [manualWeatherSelected, setManualWeatherSelected] = useState(false);
  const lastAutoWeatherKey = useRef(null);

  // Load profile preferences and wardrobe. Live weather comes from the shared
  // dashboard provider so this flow does not request location or weather twice.
  useEffect(() => {
    async function initContext() {
      try {
        // Load profile preferences
        let loadedPrefs = null;
        try {
          const cached = localStorage.getItem("pincher_profile_preferences");
          if (cached) loadedPrefs = JSON.parse(cached);
        } catch (e) {}

        if (!loadedPrefs) {
          try {
            const pRes = await fetch("/api/profile/preferences");
            if (pRes.ok) {
              const pData = await pRes.json();
              loadedPrefs = pData.preferences;
            }
          } catch (e) {}
        }
        if (loadedPrefs) {
          setUserPrefs(loadedPrefs);
        }

        const wardrobeRes = await fetch("/api/wardrobe").catch(() => null);
        if (wardrobeRes && wardrobeRes.ok) {
          const wData = await wardrobeRes.json();
          const items = wData.items || [];
          setWardrobeCount(items.length);
          setWardrobeItemsCache(items);
        }
      } catch (err) {
        console.warn("Init recommendations error:", err);
      } finally {
        setContextReady(true);
      }
    }

    initContext();
  }, []);

  const fetchRecommendations = useCallback(async (
    selectedOccasion = occasion,
    cachedItems = wardrobeItemsCache,
    targetTemp = temperature,
    dayKey = selectedDay,
    cond = weatherCondition,
    prefs = userPrefs,
    customPrompt = stylePrompt
  ) => {
    if (targetTemp === null || targetTemp === undefined || !Number.isFinite(Number(targetTemp)) || !cond) return;
    setIsLoading(true);
    setSelectedIndex(0);
    try {
      const preferredColor = prefs?.favoriteColors?.[0] || null;
      const avoidColor = prefs?.avoidColors?.[0] || null;
      const trimmedPrompt = (customPrompt || "").trim();

      const res = await fetch("/api/outfits/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          occasion: selectedOccasion,
          prompt: trimmedPrompt || undefined,
          day_of_week: dayKey,
          temperature: targetTemp,
          weather_condition: cond,
          latitude: coordinates?.latitude ?? undefined,
          longitude: coordinates?.longitude ?? undefined,
          preferred_color: preferredColor,
          avoid_color: avoidColor,
          persona: user?.persona || (prefs?.selectedStyles?.[0]?.toLowerCase()) || "classic",
          max_packets: 4,
          strict_weather: true,
        }),
      });

      if (res.ok) {
        const data = await res.json();
        setRecommendations(data.recommendations || []);
        setActiveEngine(data.engine || null);
      } else {
        let items = cachedItems.length > 0 ? cachedItems : (await (await fetch("/api/wardrobe")).json()).items || [];
        const isColdClimate = targetTemp < 18.0;
        const coldTopKeywords = ["sweater", "hoodie", "cardigan", "sweatshirt", "long sleeve", "knit", "jacket", "flannel", "wool"];
        const coldBottomExcluded = ["short", "shorts", "mini", "swim"];

        // Apply color preference filters
        const avoidList = (prefs?.avoidColors || []).map((c) => c.toLowerCase());
        const favList = (prefs?.favoriteColors || []).map((c) => c.toLowerCase());

        // Sort items so favorite colors come first, and avoided colors come last
        items = [...items].sort((a, b) => {
          const aHex = (a.color_hex || "").toLowerCase();
          const bHex = (b.color_hex || "").toLowerCase();
          const aIsFav = favList.includes(aHex) ? 1 : 0;
          const bIsFav = favList.includes(bHex) ? 1 : 0;
          const aIsAvoid = avoidList.includes(aHex) ? 1 : 0;
          const bIsAvoid = avoidList.includes(bHex) ? 1 : 0;
          return (bIsFav - aIsFav) || (aIsAvoid - bIsAvoid);
        });

        let tops = items.filter((i) => i.category.toLowerCase() === "tops");
        let bottoms = items.filter((i) => i.category.toLowerCase() === "bottoms");
        let outerwear = items.filter((i) => i.category.toLowerCase() === "outerwear");
        let dresses = items.filter((i) => i.category.toLowerCase() === "dresses");

        // Prefer non-avoid items if available
        if (tops.some((t) => !avoidList.includes((t.color_hex || "").toLowerCase()))) {
          tops = tops.filter((t) => !avoidList.includes((t.color_hex || "").toLowerCase()));
        }
        if (bottoms.some((b) => !avoidList.includes((b.color_hex || "").toLowerCase()))) {
          bottoms = bottoms.filter((b) => !avoidList.includes((b.color_hex || "").toLowerCase()));
        }

        if (isColdClimate) {
          const warmTops = tops.filter((t) => coldTopKeywords.some((k) => (t.name || "").toLowerCase().includes(k)));
          if (warmTops.length > 0) tops = warmTops;

          const longBottoms = bottoms.filter((b) => !coldBottomExcluded.some((ex) => (b.name || "").toLowerCase().includes(ex)));
          if (longBottoms.length > 0) bottoms = longBottoms;
        }

        const generated = [];
        tops.forEach((top, tIdx) => {
          bottoms.forEach((bottom, bIdx) => {
            if (generated.length < 4) {
              const pairOuterwear = isColdClimate ? (outerwear[tIdx % Math.max(1, outerwear.length)] || null) : null;
              const pairDress = dresses.length > 0 ? dresses[(tIdx + bIdx) % dresses.length] : null;

              const fallbackName = `${OCCASIONS.find((o) => o.id === selectedOccasion)?.label || "Daily"} Outfit`;
              const fallbackNote = `Coordinated look attuned to ${Math.round(targetTemp)}°C ${cond}`;
              generated.push({
                id: `packet-gen-${tIdx}-${bIdx}`,
                title: fallbackName,
                outfit_name: fallbackName,
                top,
                bottom,
                outerwear: pairOuterwear,
                dress: pairDress,
                explanation: fallbackNote,
                stylist_note: fallbackNote,
                ai_powered: false,
              });
            }
          });
        });

        setRecommendations(generated);
        setActiveEngine("client-fallback");
      }
    } catch (err) {
      console.warn("Recommendation engine fallback:", err);
    } finally {
      setIsLoading(false);
    }
  }, [occasion, wardrobeItemsCache, temperature, selectedDay, weatherCondition, userPrefs, user?.persona, stylePrompt, coordinates]);

  // Seed the stylist with observed conditions once both the profile/wardrobe
  // context and the shared browser-location weather request are ready.
  useEffect(() => {
    if (manualWeatherSelected) return;
    if (liveWeatherStatus !== "ready" || !weather) {
      if (liveWeatherStatus !== "loading-weather") {
        setTemperature(null);
        setWeatherCondition(null);
      }
      return;
    }
    if (!contextReady) return;

    setTemperature(weather.temperature);
    setWeatherCondition(weather.condition);
    const weatherKey = `${weather.observed_at || ""}:${weather.temperature}:${weather.condition}`;
    if (lastAutoWeatherKey.current !== weatherKey && wardrobeItemsCache.length > 0) {
      lastAutoWeatherKey.current = weatherKey;
      fetchRecommendations(
        "casual",
        wardrobeItemsCache,
        weather.temperature,
        selectedDay,
        weather.condition,
        userPrefs
      );
    }
  }, [
    contextReady,
    liveWeatherStatus,
    weather,
    manualWeatherSelected,
    wardrobeItemsCache,
    selectedDay,
    userPrefs,
    fetchRecommendations,
  ]);

  const handleSaveOutfit = async (outfit) => {
    if (!outfit) return;
    setSaveLoadingId(outfit.id);
    try {
      await fetch("/api/outfits/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          title: outfit.outfit_name || outfit.title,
          top_item_id: outfit.top?.id || null,
          bottom_item_id: outfit.bottom?.id || null,
          outerwear_item_id: outfit.outerwear?.id || null,
          occasion: occasion,
          harmony_score: outfit.scores?.color_harmony || 92.0,
          explanation: outfit.stylist_note || outfit.explanation || "Saved from AI Stylist",
        }),
      });

      setSavedOutfitIds((prev) => new Set([...prev, outfit.id]));
    } catch (err) {
      console.error("Failed to save outfit:", err);
    } finally {
      setSaveLoadingId(null);
    }
  };

  const needsMoreClothes = contextReady && wardrobeCount < 2;

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Editorial Lookbook Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-widest text-[#8C6212] mb-1">
            <Sparkles size={12} className="text-[#B8860B]" /> Curated Lookbook
          </span>
          <h1 className="text-2xl sm:text-3xl font-serif font-bold tracking-tight text-[#1C1917]">
            AI Stylist
          </h1>
          <p className="text-xs sm:text-sm text-[#78716C] mt-1">
            Visual outfit collages styled from your own garments, tailored to today&apos;s climate and occasion.
          </p>
        </div>

        {recommendations.length > 0 && !needsMoreClothes && (
          <button
            onClick={() => fetchRecommendations(occasion, wardrobeItemsCache, temperature, selectedDay, weatherCondition)}
            disabled={isLoading || temperature === null || !weatherCondition}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-[#EAE7E0] text-xs font-semibold text-[#1C1917] hover:border-[#B8860B] transition-colors shadow-2xs self-start sm:self-auto disabled:opacity-40"
          >
            <RefreshCw size={13} className={isLoading ? "animate-spin text-[#B8860B]" : "text-[#B8860B]"} />
            <span>Regenerate Looks</span>
          </button>
        )}
      </div>

      {/* 2. Prominent Occasion & Climate Control Card */}
      <div className="bg-white border border-[#EAE7E0] rounded-2xl p-5 sm:p-6 shadow-2xs space-y-5">
        {/* Prominent Occasion Input Bar + Quick-Select Chips */}
        <div>
          <label htmlFor="stylist-vibe-input" className="text-xs font-bold text-[#1C1917] block mb-2">
            Where are you headed?
          </label>
          <div className="flex flex-col sm:flex-row gap-2.5">
            <div className="relative flex-1">
              <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#A8A29E]" />
              <input
                id="stylist-vibe-input"
                type="text"
                value={stylePrompt}
                onChange={(e) => setStylePrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !isLoading && wardrobeCount >= 2 && temperature !== null && weatherCondition) {
                    e.preventDefault();
                    fetchRecommendations(occasion, wardrobeItemsCache, temperature, selectedDay, weatherCondition, userPrefs, stylePrompt);
                  }
                }}
                placeholder="Describe an occasion or vibe (e.g. College, Office, Casual, Party, Rainy Day...)"
                className="w-full pl-10 pr-4 py-2.5 bg-[#FAF9F6] border border-[#EAE7E0] rounded-xl text-xs sm:text-sm text-[#1C1917] placeholder:text-[#A8A29E] focus:outline-none focus:ring-2 focus:ring-[#B8860B]/30 focus:border-[#B8860B] transition-all"
              />
            </div>

            <button
              onClick={() => fetchRecommendations(occasion, wardrobeItemsCache, temperature, selectedDay, weatherCondition)}
              disabled={isLoading || wardrobeCount < 2 || temperature === null || !weatherCondition}
              className="bg-[#B8860B] hover:bg-[#8C6212] text-white px-5 py-2.5 rounded-xl font-semibold text-xs sm:text-sm flex items-center justify-center gap-2 transition-colors shadow-2xs shrink-0 disabled:opacity-50"
            >
              <Sparkles size={14} className={isLoading ? "animate-spin" : ""} />
              <span>{isLoading ? "Styling..." : "Generate Outfits"}</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 mt-3">
            <span className="text-[11px] text-[#78716C] font-medium">Quick vibes:</span>
            {VIBE_CHIPS.map((chip) => {
              const isSelected = stylePrompt.trim().toLowerCase() === chip.toLowerCase();
              return (
                <button
                  key={chip}
                  type="button"
                  onClick={() => {
                    const nextPrompt = isSelected ? "" : chip;
                    setStylePrompt(nextPrompt);
                    if (wardrobeCount >= 2) {
                      fetchRecommendations(occasion, wardrobeItemsCache, temperature, selectedDay, weatherCondition, userPrefs, nextPrompt);
                    }
                  }}
                  className={`px-3.5 py-1 rounded-full text-xs font-medium transition-all ${
                    isSelected
                      ? "bg-[#1C1917] text-white shadow-2xs"
                      : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0] hover:border-[#B8860B] hover:text-[#1C1917]"
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>
        </div>

        <div className="border-t border-[#F2EFE9] pt-4 grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Occasion & Day */}
          <div className="space-y-4">
            <div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#78716C] block mb-2">
                Dress Code
              </span>
              <div className="flex flex-wrap gap-1.5">
                {OCCASIONS.map((occ) => {
                  const isSelected = occasion === occ.id;
                  return (
                    <button
                      key={occ.id}
                      onClick={() => {
                        setOccasion(occ.id);
                        if (wardrobeCount >= 2) {
                          fetchRecommendations(occ.id, wardrobeItemsCache, temperature, selectedDay, weatherCondition);
                        }
                      }}
                      className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                        isSelected
                          ? "bg-[#FDFBF7] text-[#8C6212] border border-[#B8860B] font-semibold"
                          : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0] hover:border-stone-300"
                      }`}
                    >
                      {occ.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#78716C] block mb-2">
                Day Profile
              </span>
              <div className="flex flex-wrap gap-1.5">
                {WEEKDAYS.map((day) => {
                  const isSelected = selectedDay === day.id;
                  return (
                    <button
                      key={day.id}
                      onClick={() => {
                        setSelectedDay(day.id);
                        if (wardrobeCount >= 2) {
                          fetchRecommendations(occasion, wardrobeItemsCache, temperature, day.id, weatherCondition);
                        }
                      }}
                      className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                        isSelected
                          ? "bg-[#FDFBF7] text-[#8C6212] border border-[#B8860B] font-semibold"
                          : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0] hover:border-stone-300"
                      }`}
                    >
                      {day.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Weather Controls */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#78716C]">
                Climate Context
              </span>
              <button
                onClick={() => setShowAdvancedWeather(!showAdvancedWeather)}
                className="text-xs text-[#8C6212] hover:underline flex items-center gap-0.5 font-medium"
              >
                <span>Custom temp</span>
                {showAdvancedWeather ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
              </button>
            </div>

            <div className="flex items-center gap-2 mb-2.5 flex-wrap">
              <span className="text-base" aria-hidden="true">{weather && !manualWeatherSelected ? weather.icon : "🌡️"}</span>
              {temperature !== null && weatherCondition ? (
                <>
                  <span className="text-xs font-bold text-[#1C1917]">
                    {Math.round(temperature)}°C
                  </span>
                  <span className="text-xs text-[#78716C]">
                    {weatherCondition}{manualWeatherSelected ? " · Manual scenario" : ""}
                  </span>
                </>
              ) : (
                <span className="text-xs text-[#78716C]">
                  {liveWeatherStatus.startsWith("loading") ? liveWeatherMessage : "Weather unavailable · choose a preset or retry"}
                </span>
              )}
              {weather && manualWeatherSelected && (
                <button
                  type="button"
                  onClick={() => {
                    setManualWeatherSelected(false);
                    setTemperature(weather.temperature);
                    setWeatherCondition(weather.condition);
                    lastAutoWeatherKey.current = `${weather.observed_at || ""}:${weather.temperature}:${weather.condition}`;
                    if (wardrobeCount >= 2) {
                      fetchRecommendations(occasion, wardrobeItemsCache, weather.temperature, selectedDay, weather.condition);
                    }
                  }}
                  className="ml-1 text-[11px] text-[#8C6212] hover:underline font-medium"
                >
                  Use local weather
                </button>
              )}
              {!weather && !liveWeatherStatus.startsWith("loading") && (
                <button type="button" onClick={refreshWeather} className="ml-1 text-[11px] text-[#8C6212] hover:underline font-medium">
                  Retry
                </button>
              )}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {WEATHER_PRESETS.map((preset) => {
                const Icon = preset.icon;
                const isActive = manualWeatherSelected && Math.round(temperature) === preset.temp;
                return (
                  <button
                    key={preset.label}
                    onClick={() => {
                      setManualWeatherSelected(true);
                      setTemperature(preset.temp);
                      setWeatherCondition(preset.cond);
                      if (wardrobeCount >= 2) {
                        fetchRecommendations(occasion, wardrobeItemsCache, preset.temp, selectedDay, preset.cond);
                      }
                    }}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs transition-colors ${
                      isActive
                        ? "bg-[#FDFBF7] text-[#8C6212] border border-[#B8860B] font-semibold"
                        : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0] hover:border-stone-300"
                    }`}
                  >
                    <Icon size={12} className={isActive ? "text-[#B8860B]" : "text-[#78716C]"} />
                    <span>{preset.label}</span>
                    <span className="text-[10px] text-[#A8A29E]">({preset.temp}°C)</span>
                  </button>
                );
              })}
            </div>

            {showAdvancedWeather && (
              <div className="mt-3 pt-3 border-t border-[#F2EFE9] flex items-center gap-3">
                <span className="text-xs text-[#57534E] shrink-0">Custom Temp:</span>
                <input
                  type="range"
                  min="-5"
                  max="40"
                  value={temperature ?? (weather ? weather.temperature : 20)}
                  onChange={(e) => {
                    const val = parseFloat(e.target.value);
                    setManualWeatherSelected(true);
                    setTemperature(val);
                    const customCondition = weatherCondition || "Custom";
                    setWeatherCondition(customCondition);
                    if (wardrobeCount >= 2) {
                      fetchRecommendations(occasion, wardrobeItemsCache, val, selectedDay, customCondition);
                    }
                  }}
                  className="w-36 accent-[#B8860B]"
                />
                <span className="text-xs font-bold text-[#1C1917]">{temperature === null ? "—" : `${Math.round(temperature)}°C`}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 3. Empty State (< 2 wardrobe items), Pulsing Skeletons, or Lookbook Collage Cards */}
      {needsMoreClothes ? (
        <div className="bg-white border border-dashed border-[#D6CFC2] rounded-2xl p-8 sm:p-12 text-center shadow-2xs max-w-2xl mx-auto">
          <div className="w-16 h-16 rounded-2xl bg-[#FAF9F6] border border-[#EAE7E0] flex items-center justify-center text-[#B8860B] mx-auto mb-4">
            <Shirt size={30} />
          </div>
          <h2 className="text-xl font-serif font-bold text-[#1C1917]">
            Add at least 2 garments to unlock AI Lookbooks
          </h2>
          <p className="text-xs sm:text-sm text-[#78716C] max-w-md mx-auto mt-2 mb-6 leading-relaxed">
            You currently have {wardrobeCount} {wardrobeCount === 1 ? "item" : "items"} in your closet. Upload a top and bottom (or outerwear/dress) so Pincher&apos;s AI Stylist can pair your real clothes into weather-ready outfits.
          </p>
          <Link
            href="/dashboard/upload"
            className="inline-flex items-center gap-2 px-6 py-2.5 bg-[#B8860B] hover:bg-[#8C6212] text-white rounded-xl text-xs sm:text-sm font-semibold transition-colors shadow-xs"
          >
            <Upload size={15} />
            <span>Upload Wardrobe Pieces</span>
          </Link>
        </div>
      ) : isLoading ? (
        /* Pulsing Skeleton Loaders during Outfit Generation */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="bg-white border border-[#EAE7E0] rounded-2xl p-5 shadow-2xs animate-pulse space-y-4"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="h-5 w-28 bg-stone-200/80 rounded-full" />
                <div className="h-7 w-24 bg-stone-100 rounded-lg" />
              </div>
              <div className="h-6 w-3/4 bg-stone-200/80 rounded-md" />
              <div className="grid grid-cols-2 gap-2.5">
                {[1, 2, 3, 4].map((slot) => (
                  <div key={slot} className="aspect-[3/4] rounded-xl bg-[#FAF9F6] border border-[#F2EFE9]" />
                ))}
              </div>
              <div className="rounded-xl bg-[#FAF9F6] p-3 space-y-2 border-l-2 border-stone-200">
                <div className="h-3 w-full bg-stone-200/70 rounded" />
                <div className="h-3 w-4/5 bg-stone-200/60 rounded" />
              </div>
            </div>
          ))}
        </div>
      ) : recommendations.length > 0 ? (
        /* Visual Lookbook Collage Cards */
        <div
          className={`grid grid-cols-1 gap-5 ${
            recommendations.length === 1
              ? "max-w-2xl"
              : recommendations.length === 2
              ? "lg:grid-cols-2"
              : "md:grid-cols-2 xl:grid-cols-3"
          }`}
        >
          {recommendations.map((outfit, idx) => {
            const pieces = getOutfitPieces(outfit);
            const isSaved = savedOutfitIds.has(outfit.id);
            const isSaving = saveLoadingId === outfit.id;
            const isSelected = idx === selectedIndex;

            return (
              <article
                key={outfit.id || idx}
                onClick={() => setSelectedIndex(idx)}
                className={`bg-white rounded-2xl border p-5 shadow-2xs transition-all flex flex-col justify-between gap-4 cursor-pointer ${
                  isSelected
                    ? "border-[#B8860B]/70 ring-1 ring-[#B8860B]/20 shadow-md"
                    : "border-[#EAE7E0] hover:border-[#D4AF37]"
                }`}
              >
                <div className="space-y-4">
                  {/* Top Meta Row: AI Stylist / Smart Match Badge + Save Outfit Button */}
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold ${
                        outfit.ai_powered
                          ? "bg-[#FDFBF7] text-[#8C6212] border border-[#E8DCC0]"
                          : "bg-[#FAF9F6] text-[#57534E] border border-[#EAE7E0]"
                      }`}
                    >
                      <Sparkles size={11} className={outfit.ai_powered ? "text-[#B8860B]" : "text-[#78716C]"} />
                      <span>
                        {outfit.ai_powered ? "AI Stylist · Gemini" : "Smart Match"}
                      </span>
                    </span>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleSaveOutfit(outfit);
                      }}
                      disabled={isSaved || isSaving}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                        isSaved
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : "bg-[#FAF9F6] hover:bg-[#FDFBF7] text-[#1C1917] border border-[#EAE7E0] hover:border-[#B8860B]"
                      }`}
                    >
                      {isSaved ? <Check size={13} /> : <Bookmark size={13} />}
                      <span>{isSaving ? "Saving..." : isSaved ? "Saved" : "Save Outfit"}</span>
                    </button>
                  </div>

                  {/* Outfit Name */}
                  <div>
                    <h2 className="text-lg font-serif font-bold text-[#1C1917] leading-snug">
                      {outfit.outfit_name || outfit.title}
                    </h2>
                    {outfit.weather_badge && (
                      <p className="text-[11px] text-[#78716C] mt-0.5">
                        {outfit.weather_badge}
                        {outfit.harmony_tag ? ` · ${outfit.harmony_tag}` : ""}
                      </p>
                    )}
                  </div>

                  {/* Visual Collage Pairing Clothing Images */}
                  <div className="grid grid-cols-2 gap-2.5">
                    {pieces.slice(0, 4).map(({ slot, item }) => (
                      <div
                        key={`${slot}-${item.id}`}
                        className="rounded-xl bg-[#FAF9F6] border border-[#F2EFE9] p-2.5 flex flex-col"
                      >
                        <div className="aspect-[3/4] w-full flex items-center justify-center overflow-hidden">
                          <img
                            src={item.image_url}
                            alt={item.name}
                            className="max-h-full max-w-full object-contain"
                          />
                        </div>
                        <div className="mt-2 pt-1.5 border-t border-[#EAE7E0]/70 flex items-center justify-between gap-1.5">
                          <span className="text-[10px] font-semibold text-[#1C1917] truncate" title={item.name}>
                            {item.name}
                          </span>
                          <span
                            className="w-2.5 h-2.5 rounded-full border border-black/15 shrink-0"
                            style={{ backgroundColor: item.color_hex || "#111111" }}
                            title={item.color_name || slot}
                          />
                        </div>
                        <span className="text-[9px] uppercase tracking-wider text-[#78716C] mt-0.5">
                          {slot}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Stylist Note Callout */}
                {(outfit.stylist_note || outfit.explanation) && (
                  <div className="rounded-xl bg-[#FAF9F6] border border-[#EAE7E0] border-l-2 border-l-[#B8860B] p-3">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-[#8C6212] mb-1">
                      Stylist Note
                    </p>
                    <p className="text-xs text-[#57534E] leading-relaxed">
                      {outfit.stylist_note || outfit.explanation}
                    </p>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      ) : (
        <div className="bg-white border border-dashed border-[#EAE7E0] rounded-2xl p-8 text-center shadow-2xs">
          <p className="text-xs sm:text-sm text-[#78716C]">
            Choose an occasion, quick vibe, or climate preset above and click <strong>Generate Outfits</strong>.
          </p>
        </div>
      )}
    </div>
  );
}

