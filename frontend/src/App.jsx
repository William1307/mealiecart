import { useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getAuthSession, getHealth, login, logout } from "./api.js";
import Dashboard from "./pages/Dashboard.jsx";
import MealPlan from "./pages/MealPlan.jsx";
import ShoppingList from "./pages/ShoppingList.jsx";
import Logs from "./pages/Logs.jsx";
import Settings from "./pages/Settings.jsx";

const NAV = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/mealplan", label: "Meal Plan" },
  { to: "/shoppinglist", label: "Shopping List" },
  { to: "/logs", label: "Logs" },
  { to: "/settings", label: "Settings" },
];

function StatusDot({ state, label }) {
  const color =
    state === "ok" ? "bg-emerald-500" : state === "err" ? "bg-red-500" : "bg-gray-500";
  return (
    <div className="flex items-center gap-2 text-sm text-gray-300">
      <span className={`h-2.5 w-2.5 rounded-full ${color}`} />
      {label}
    </div>
  );
}

function Login({ onAuthenticated }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await login(username, password);
      onAuthenticated();
    } catch {
      setError("Incorrect username or password.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#0b0f17] px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-gray-800 bg-[#111827] p-8 shadow-2xl">
        <div className="mb-8 text-center">
          <div className="mb-3 text-4xl">🛒</div>
          <h1 className="text-2xl font-bold text-emerald-400">MealieCart</h1>
          <p className="mt-2 text-sm text-gray-400">Sign in to manage your shopping pipeline</p>
        </div>
        <label className="mb-2 block text-sm font-medium text-gray-300" htmlFor="username">Username</label>
        <input id="username" autoComplete="username" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} className="mb-4 w-full rounded-lg border border-gray-700 bg-gray-950 px-3 py-2.5 outline-none focus:border-emerald-500" required />
        <label className="mb-2 block text-sm font-medium text-gray-300" htmlFor="password">Password</label>
        <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-gray-700 bg-gray-950 px-3 py-2.5 outline-none focus:border-emerald-500" required />
        {error && <p role="alert" className="mt-3 text-sm text-red-400">{error}</p>}
        <button disabled={submitting} className="mt-6 w-full rounded-lg bg-emerald-600 px-4 py-2.5 font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-60">
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}

function Sidebar({ onLogout }) {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 30000,
  });

  return (
    <aside className="flex w-60 flex-col border-r border-gray-800 bg-[#0e1420] p-4">
      <h1 className="mb-6 text-xl font-bold text-emerald-400">🛒 MealieCart</h1>
      <nav className="flex flex-col gap-1">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) =>
              `rounded-lg px-3 py-2 text-sm font-medium transition ${
                isActive
                  ? "bg-emerald-600/20 text-emerald-300"
                  : "text-gray-400 hover:bg-gray-800 hover:text-gray-200"
              }`
            }
          >
            {item.label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto flex flex-col gap-2 border-t border-gray-800 pt-4">
        <p className="text-xs uppercase tracking-wide text-gray-500">Connections</p>
        <StatusDot state={health?.mealie} label="Mealie" />
        <StatusDot state={health?.ollama} label="Ollama" />
        <StatusDot state={health?.store} label="Store" />
        <button onClick={onLogout} className="mt-3 rounded-lg px-3 py-2 text-left text-sm text-gray-400 hover:bg-gray-800 hover:text-gray-200">Sign out</button>
      </div>
    </aside>
  );
}

export default function App() {
  const queryClient = useQueryClient();
  const { data: session, isLoading } = useQuery({
    queryKey: ["auth-session"],
    queryFn: getAuthSession,
    retry: false,
  });
  if (isLoading) return <div className="flex min-h-screen items-center justify-center text-gray-400">Loading…</div>;
  if (!session?.authenticated) {
    return <Login onAuthenticated={() => queryClient.invalidateQueries({ queryKey: ["auth-session"] })} />;
  }
  async function signOut() {
    await logout();
    queryClient.clear();
    queryClient.setQueryData(["auth-session"], { authenticated: false });
  }
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar onLogout={signOut} />
      <main className="flex-1 overflow-y-auto p-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/mealplan" element={<MealPlan />} />
          <Route path="/shoppinglist" element={<ShoppingList />} />
          <Route path="/logs" element={<Logs />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  );
}
