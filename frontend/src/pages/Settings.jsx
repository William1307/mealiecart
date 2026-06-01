import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getHealth, getSettings, getStores, saveSettings } from "../api.js";

function Field({ label, children, hint }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-gray-300">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-gray-500">{hint}</span>}
    </label>
  );
}

const inputCls =
  "w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-100 outline-none focus:border-emerald-500";

export default function Settings() {
  const qc = useQueryClient();
  const { data: loaded } = useQuery({ queryKey: ["settings"], queryFn: getSettings });
  const { data: stores } = useQuery({ queryKey: ["stores"], queryFn: getStores });

  const [form, setForm] = useState(null);
  useEffect(() => {
    if (loaded && !form) setForm(loaded);
  }, [loaded, form]);

  const saveMut = useMutation({
    mutationFn: saveSettings,
    onSuccess: (data) => {
      setForm(data);
      qc.invalidateQueries({ queryKey: ["settings"] });
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });

  const healthMut = useMutation({ mutationFn: getHealth });

  if (!form) return <p className="text-gray-500">Loading…</p>;

  const set = (path, value) => {
    setForm((prev) => {
      const next = structuredClone(prev);
      let obj = next;
      for (let i = 0; i < path.length - 1; i++) obj = obj[path[i]];
      obj[path[path.length - 1]] = value;
      return next;
    });
  };

  const activeStore = form.active_store;
  const storeCreds = form.stores[activeStore] || { email: "", password: "", store_url: "" };
  const health = healthMut.data;

  return (
    <div className="max-w-2xl space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Settings</h1>
        <button
          onClick={() => saveMut.mutate(form)}
          disabled={saveMut.isPending}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
        >
          {saveMut.isPending ? "Saving…" : "Save settings"}
        </button>
      </div>

      {saveMut.isSuccess && <p className="text-sm text-emerald-400">Saved.</p>}
      {saveMut.isError && <p className="text-sm text-red-400">{saveMut.error.message}</p>}

      {/* Mealie */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Mealie</h2>
        <Field label="Mealie URL">
          <input
            className={inputCls}
            value={form.mealie_url}
            onChange={(e) => set(["mealie_url"], e.target.value)}
          />
        </Field>
        <Field label="API token" hint="Stored server-side; shown redacted after save.">
          <input
            className={inputCls}
            type="password"
            value={form.mealie_token}
            onChange={(e) => set(["mealie_token"], e.target.value)}
          />
        </Field>
      </section>

      {/* Ollama */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Ollama</h2>
        <Field label="Ollama URL">
          <input
            className={inputCls}
            value={form.ollama_url}
            onChange={(e) => set(["ollama_url"], e.target.value)}
          />
        </Field>
        <Field label="Model">
          <input
            className={inputCls}
            value={form.ollama_model}
            onChange={(e) => set(["ollama_model"], e.target.value)}
          />
        </Field>
      </section>

      {/* Store */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Store</h2>
        <Field label="Active store">
          <select
            className={inputCls}
            value={activeStore}
            onChange={(e) => set(["active_store"], e.target.value)}
          >
            {(stores || []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Email">
          <input
            className={inputCls}
            value={storeCreds.email}
            onChange={(e) => set(["stores", activeStore, "email"], e.target.value)}
          />
        </Field>
        <Field label="Password" hint="Stored server-side; shown redacted after save.">
          <input
            className={inputCls}
            type="password"
            value={storeCreds.password}
            onChange={(e) => set(["stores", activeStore, "password"], e.target.value)}
          />
        </Field>
        <Field label="Store URL">
          <input
            className={inputCls}
            value={storeCreds.store_url}
            onChange={(e) => set(["stores", activeStore, "store_url"], e.target.value)}
          />
        </Field>
      </section>

      {/* Schedule */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Schedule</h2>
        <label className="flex items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={form.schedule.enabled}
            onChange={(e) => set(["schedule", "enabled"], e.target.checked)}
          />
          Enable weekly schedule
        </label>
        <Field label="Cron expression" hint="5-field cron, e.g. 0 9 * * MON">
          <input
            className={inputCls}
            value={form.schedule.cron}
            onChange={(e) => set(["schedule", "cron"], e.target.value)}
          />
        </Field>
      </section>

      {/* Matching */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Matching</h2>
        <Field label={`Confidence threshold: ${Math.round(form.matching.confidence_threshold * 100)}%`}>
          <input
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={form.matching.confidence_threshold}
            onChange={(e) =>
              set(["matching", "confidence_threshold"], parseFloat(e.target.value))
            }
            className="w-full"
          />
        </Field>
        <label className="flex items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={form.matching.review_below_threshold}
            onChange={(e) => set(["matching", "review_below_threshold"], e.target.checked)}
          />
          Pause for review when items fall below threshold
        </label>
      </section>

      {/* Notifications */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <h2 className="text-sm font-semibold text-gray-300">Notifications</h2>
        <Field label="Apprise / ntfy URL" hint="e.g. ntfy://ntfy.sh/mealiecart">
          <input
            className={inputCls}
            value={form.notification_url}
            onChange={(e) => set(["notification_url"], e.target.value)}
          />
        </Field>
      </section>

      {/* Test connections */}
      <section className="space-y-3 rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-300">Test connections</h2>
          <button
            onClick={() => healthMut.mutate()}
            disabled={healthMut.isPending}
            className="rounded-lg bg-gray-700 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-600 disabled:opacity-40"
          >
            {healthMut.isPending ? "Testing…" : "Run test"}
          </button>
        </div>
        <p className="text-xs text-gray-500">Save first — tests use the stored config.</p>
        {health && (
          <div className="flex gap-4 text-sm">
            {["mealie", "ollama", "store"].map((k) => (
              <span key={k} className="flex items-center gap-2 capitalize text-gray-300">
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    health[k] === "ok" ? "bg-emerald-500" : "bg-red-500"
                  }`}
                />
                {k}
              </span>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
