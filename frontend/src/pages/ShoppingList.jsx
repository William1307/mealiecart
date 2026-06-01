import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { continueRun, getShoppingList, updateShoppingItem } from "../api.js";

function ConfidenceBadge({ value }) {
  const pct = Math.round((value || 0) * 100);
  let cls = "bg-red-600/20 text-red-300";
  if (value >= 0.8) cls = "bg-emerald-600/20 text-emerald-300";
  else if (value >= 0.6) cls = "bg-amber-600/20 text-amber-300";
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{pct}%</span>;
}

function ItemRow({ item, onSave }) {
  const [query, setQuery] = useState(item.search_query || "");
  const [editing, setEditing] = useState(false);
  const dirty = query !== item.search_query;

  return (
    <tr className={`border-b border-gray-800 ${item.skip ? "opacity-40" : ""}`}>
      <td className="px-3 py-2 text-sm text-gray-200">{item.original}</td>
      <td className="px-3 py-2">
        {editing ? (
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded bg-gray-800 px-2 py-1 text-sm text-gray-100 outline-none focus:ring-1 focus:ring-emerald-500"
          />
        ) : (
          <button
            onClick={() => setEditing(true)}
            className="text-left text-sm text-gray-300 hover:text-emerald-300"
          >
            {item.search_query || <span className="italic text-gray-600">click to set</span>}
          </button>
        )}
      </td>
      <td className="px-3 py-2 text-center">
        <ConfidenceBadge value={item.confidence} />
        {item.flagged && (
          <span className="ml-2 text-xs text-amber-400">flagged</span>
        )}
      </td>
      <td className="px-3 py-2">
        <div className="flex items-center justify-end gap-2">
          {(editing || dirty) && (
            <button
              onClick={() => {
                onSave(item.item_id, { search_query: query });
                setEditing(false);
              }}
              className="rounded bg-emerald-600 px-2 py-1 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Save
            </button>
          )}
          <button
            onClick={() => onSave(item.item_id, { skip: !item.skip })}
            className={`rounded px-2 py-1 text-xs font-semibold ${
              item.skip
                ? "bg-gray-700 text-gray-300"
                : "bg-gray-800 text-gray-400 hover:bg-gray-700"
            }`}
          >
            {item.skip ? "Skipped" : "Skip"}
          </button>
        </div>
      </td>
    </tr>
  );
}

export default function ShoppingList() {
  const qc = useQueryClient();
  const [showModal, setShowModal] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["shoppinglist"],
    queryFn: getShoppingList,
    refetchInterval: 4000,
  });

  const updateMut = useMutation({
    mutationFn: ({ id, update }) => updateShoppingItem(id, update),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shoppinglist"] }),
  });
  const continueMut = useMutation({
    mutationFn: continueRun,
    onSuccess: () => {
      setShowModal(false);
      qc.invalidateQueries({ queryKey: ["shoppinglist"] });
      qc.invalidateQueries({ queryKey: ["run-status"] });
    },
  });

  const items = data?.items || [];
  const flagged = data?.flagged ?? 0;
  const awaitingReview = data?.status === "AWAITING_REVIEW";
  // "Send to cart" only enabled when awaiting review AND nothing still flagged.
  const canSend = awaitingReview && flagged === 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Shopping List</h1>
        <button
          onClick={() => setShowModal(true)}
          disabled={!canSend}
          title={
            !awaitingReview
              ? "Available when the pipeline is awaiting review"
              : flagged > 0
              ? `${flagged} item(s) still flagged`
              : "Send cart"
          }
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
        >
          Send to cart
        </button>
      </div>

      {flagged > 0 && (
        <p className="rounded-lg bg-amber-900/30 px-3 py-2 text-sm text-amber-300">
          {flagged} item(s) below confidence threshold — review the search query or skip them.
        </p>
      )}

      {isLoading && <p className="text-gray-500">Loading…</p>}
      {!isLoading && items.length === 0 && (
        <p className="text-gray-500">
          No shopping list yet. Start a run from the Dashboard to generate one.
        </p>
      )}

      {items.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-gray-800">
          <table className="w-full">
            <thead className="bg-[#0e1420] text-left text-xs uppercase text-gray-500">
              <tr>
                <th className="px-3 py-2">Ingredient</th>
                <th className="px-3 py-2">Search query</th>
                <th className="px-3 py-2 text-center">Confidence</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="bg-[#0b0f17]">
              {items.map((item) => (
                <ItemRow
                  key={item.item_id}
                  item={item}
                  onSave={(id, update) => updateMut.mutate({ id, update })}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
          <div className="w-96 rounded-xl border border-gray-700 bg-[#0e1420] p-6">
            <h3 className="mb-2 text-lg font-bold">Send to cart?</h3>
            <p className="mb-4 text-sm text-gray-400">
              The pipeline will resume and fill the cart on the store. You will still
              confirm and pay manually on the store website.
            </p>
            {continueMut.isError && (
              <p className="mb-2 text-sm text-red-400">{continueMut.error.message}</p>
            )}
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setShowModal(false)}
                className="rounded-lg bg-gray-700 px-4 py-2 text-sm text-gray-200 hover:bg-gray-600"
              >
                Cancel
              </button>
              <button
                onClick={() => continueMut.mutate()}
                disabled={continueMut.isPending}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
              >
                {continueMut.isPending ? "Sending…" : "Confirm"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
