import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { generateMealplan, getMealplan, getSettings } from "../api.js";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function groupByDate(entries) {
  const map = {};
  for (const e of entries || []) {
    const date = e.date || e.entryType || "?";
    (map[date] = map[date] || []).push(e);
  }
  return map;
}

export default function MealPlan() {
  const qc = useQueryClient();
  const { data: entries, isLoading, isError, error } = useQuery({
    queryKey: ["mealplan"],
    queryFn: getMealplan,
  });
  const { data: settings } = useQuery({ queryKey: ["settings"], queryFn: getSettings });

  const genMut = useMutation({
    mutationFn: generateMealplan,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["mealplan"] }),
  });

  const byDate = groupByDate(entries);
  const dates = Object.keys(byDate).sort();
  const mealieBase = settings?.mealie_url?.replace(/\/$/, "");

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Meal Plan</h1>
        <button
          onClick={() => genMut.mutate()}
          disabled={genMut.isPending}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
        >
          {genMut.isPending ? "Generating…" : "Regenerate week"}
        </button>
      </div>

      {genMut.isError && (
        <p className="rounded-lg bg-red-900/40 px-3 py-2 text-sm text-red-300">
          {genMut.error.message}
        </p>
      )}
      {isError && (
        <p className="rounded-lg bg-red-900/40 px-3 py-2 text-sm text-red-300">{error.message}</p>
      )}
      {isLoading && <p className="text-gray-500">Loading…</p>}

      {!isLoading && dates.length === 0 && (
        <p className="text-gray-500">No meal plan yet. Click “Regenerate week”.</p>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
        {dates.map((date, i) => (
          <div key={date} className="rounded-xl border border-gray-800 bg-[#0e1420] p-3">
            <p className="mb-2 text-xs font-semibold uppercase text-gray-500">
              {DAYS[i % 7]} · {date}
            </p>
            <div className="space-y-2">
              {byDate[date].map((entry, j) => {
                const recipe = entry.recipe || {};
                const name = recipe.name || entry.title || "—";
                const slug = recipe.slug;
                const inner = (
                  <span className="text-sm text-gray-200">{name}</span>
                );
                return slug && mealieBase ? (
                  <a
                    key={j}
                    href={`${mealieBase}/recipe/${slug}`}
                    target="_blank"
                    rel="noreferrer"
                    className="block rounded-lg bg-gray-800/60 px-2 py-1.5 hover:bg-gray-700"
                  >
                    {inner}
                  </a>
                ) : (
                  <div key={j} className="rounded-lg bg-gray-800/60 px-2 py-1.5">
                    {inner}
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
