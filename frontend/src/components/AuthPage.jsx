import { Poster } from "./art.jsx";

// Titles from the demo data. They are drawn here, so they need not be in the database.
const WALL = [
  { title: "Orbit of Glass", genres: ["Sci-Fi"] }, { title: "Paper Kites", genres: ["Family"] },
  { title: "Chai & Chaos", genres: ["Comedy"] }, { title: "Night Shift at Platform 9", genres: ["Mystery"] },
];

/** A form beside a wall of posters. */
export default function AuthPage({ title, intro, children, onSubmit }) {
  return (
    <div className="grid items-center gap-12 pt-10 md:grid-cols-2 md:pt-14">
      <form onSubmit={onSubmit} className="mx-auto w-full max-w-sm space-y-4">
        <h1 className="title text-4xl sm:text-5xl">{title}</h1>
        <p className="soft !mb-6 text-lg">{intro}</p>
        {children}
      </form>
      <div aria-hidden="true" className="hidden grid-cols-2 gap-4 md:grid">
        {WALL.map((film, i) => <Poster key={film.title} film={film} className={`rounded-xl ${i % 2 ? "translate-y-8" : ""}`} />)}
      </div>
    </div>
  );
}
