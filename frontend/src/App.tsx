import { NavLink, Route, Routes } from "react-router-dom";
import { FolderGit2, LayoutDashboard, MessageSquare, Play, ScrollText, ShieldAlert } from "lucide-react";
import Dashboard from "./pages/Dashboard";
import Repositories from "./pages/Repositories";
import NewInvestigation from "./pages/NewInvestigation";
import Live from "./pages/Live";
import InvestigationView from "./pages/InvestigationView";
import Reports from "./pages/Reports";
import Chat from "./pages/Chat";

const nav = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/repositories", label: "Repositories", icon: FolderGit2 },
  { to: "/new", label: "New investigation", icon: Play },
  { to: "/reports", label: "Incident reports", icon: ScrollText },
  { to: "/chat", label: "Codebase chat", icon: MessageSquare },
];

export default function App() {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-line bg-panel md:w-60 md:border-r">
        <div className="flex items-center gap-2 p-4 font-semibold"><ShieldAlert className="h-5 w-5 text-accent" />ACII</div>
        <nav className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col" aria-label="Main">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `flex items-center gap-2 whitespace-nowrap rounded-md px-3 py-2 text-sm ${isActive ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5"}`}>
              <Icon className="h-4 w-4" />{label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="flex-1 p-4 md:p-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/repositories" element={<Repositories />} />
          <Route path="/new" element={<NewInvestigation />} />
          <Route path="/live/:id" element={<Live />} />
          <Route path="/investigations/:id" element={<InvestigationView />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/chat" element={<Chat />} />
        </Routes>
      </main>
    </div>
  );
}
