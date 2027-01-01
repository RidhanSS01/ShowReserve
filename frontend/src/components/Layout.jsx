import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth.jsx";
import { useToast } from "../toast.jsx";
import { Coin } from "./ui.jsx";

const link = ({ isActive }) =>
  `inline-flex min-h-11 items-center gap-1.5 border-b-3 px-1 pt-1 font-medium whitespace-nowrap ${
    isActive ? "border-marigold" : "border-transparent text-soft hover:text-ink"}`;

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
      <header className="border-b border-line bg-panel">
        <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 px-4 pt-2 sm:px-6">
          <Link to="/" className="title mr-auto flex min-h-11 items-center text-xl">Show<span className="text-[#a56a00]">Reserve</span></Link>
          {user ? (
            <button className="soft min-h-11 pt-0.5 hover:text-ink sm:order-last" onClick={leave}>Sign out</button>
          ) : (
            <>
              <NavLink to="/signin" className={link}>Sign in</NavLink>
              <Link to="/signup" className="btn btn-small">Sign up</Link>
            </>
          )}
          {user && (
            <div className="-mx-4 flex w-[calc(100%+2rem)] gap-x-3 overflow-x-auto px-4 sm:mx-0 sm:w-auto sm:gap-x-5 sm:px-0">
              <NavLink to="/" end className={link}>Films</NavLink>
              {user.has_assistant && <NavLink to="/assistant" className={link}>Assistant</NavLink>}
              <NavLink to="/bookings" className={link}>Bookings</NavLink>
              <NavLink to="/wallet" className={link} aria-label={`Wallet, ${user.balance} coins`}><Coin /> {user.balance.toLocaleString()}</NavLink>
              {user.is_admin && <NavLink to="/admin" className={link}>Admin</NavLink>}
            </div>
          )}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-16 sm:px-6"><Outlet /></main>
      <footer className="soft border-t border-line px-4 py-6 text-center text-sm">
        ShowReserve is a demo. The films are made up and coins have no real value.
      </footer>
    </div>
  );
}
