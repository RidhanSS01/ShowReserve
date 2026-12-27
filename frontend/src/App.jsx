import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { useAuth } from "./auth.jsx";
import Layout from "./components/Layout.jsx";
import { Spinner } from "./components/ui.jsx";
import Admin from "./pages/Admin.jsx";
import Assistant from "./pages/Assistant.jsx";
import Bookings from "./pages/Bookings.jsx";
import Movie from "./pages/Movie.jsx";
import Movies from "./pages/Movies.jsx";
import Seats from "./pages/Seats.jsx";
import SignIn from "./pages/SignIn.jsx";
import SignUp from "./pages/SignUp.jsx";
import Ticket from "./pages/Ticket.jsx";
import Wallet from "./pages/Wallet.jsx";

function RequireUser({ admin = false, children }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <Spinner />;
  if (!user) return <Navigate to="/signin" replace state={{ from: location.pathname }} />;
  if (admin && !user.is_admin) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Movies />} />
        <Route path="movies/:movieId" element={<Movie />} />
        <Route path="tickets/:bookingId" element={<Ticket />} />
        <Route path="signin" element={<SignIn />} />
        <Route path="signup" element={<SignUp />} />
        <Route path="shows/:showId" element={<RequireUser><Seats /></RequireUser>} />
        <Route path="assistant" element={<RequireUser><Assistant /></RequireUser>} />
        <Route path="bookings" element={<RequireUser><Bookings /></RequireUser>} />
        <Route path="wallet" element={<RequireUser><Wallet /></RequireUser>} />
        <Route path="admin" element={<RequireUser admin><Admin /></RequireUser>} />
        <Route path="*" element={
          <div className="py-20 text-center">
            <h1 className="mb-4 text-3xl font-bold">Page not found</h1>
            <Link to="/" className="btn">Back to movies</Link>
          </div>
        } />
      </Route>
    </Routes>
  );
}
