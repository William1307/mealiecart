import { NavLink, Route, Routes } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getHealth } from "./api.js";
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

function Sidebar() {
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
      </div>
    </aside>
  );
}

export default function App() {
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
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
