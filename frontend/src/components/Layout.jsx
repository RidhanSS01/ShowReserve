import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth.jsx";
import { useToast } from "../toast.jsx";

const link = ({ isActive }) =>
  `rounded-md px-3 py-1.5 text-sm ${isActive ? "bg-zinc-200 dark:bg-zinc-800" : "hover:bg-zinc-100 dark:hover:bg-zinc-900"}`;

export default function Layout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const leave = async () => {
    try {
      await signOut();
      navigate("/");
    } catch (e) {
      toast(e.message);
    }
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-zinc-200 dark:border-zinc-800">
        <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 py-3">
          <Link to="/" className="mr-auto flex items-center gap-2 text-lg font-bold">
            <img src="/logo.svg" alt="" className="size-7" /> ShowReserve
          </Link>
          <NavLink to="/" end className={link}>Movies</NavLink>
          {user ? (
            <>
              {user.has_assistant && <NavLink to="/assistant" className={link}>Assistant</NavLink>}
              <NavLink to="/bookings" className={link}>My bookings</NavLink>
              <NavLink to="/wallet" className={link}>{user.balance.toLocaleString()} coins</NavLink>
              {user.is_admin && <NavLink to="/admin" className={link}>Admin</NavLink>}
              <button className="btn btn-ghost" onClick={leave}>Sign out</button>
            </>
          ) : (
            <>
              <NavLink to="/signin" className={link}>Sign in</NavLink>
              <Link to="/signup" className="btn">Sign up</Link>
            </>
          )}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="muted border-t border-zinc-200 py-6 text-center dark:border-zinc-800">
        ShowReserve · a demo project · coins have no real-world value
      </footer>
    </div>
  );
}
