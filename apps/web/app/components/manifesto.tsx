export default function Manifesto() {
  return (
    <section className="w-full bg-black px-4 py-24">
      <div className="mx-auto max-w-3xl">
        <div className="space-y-8 text-2xl leading-relaxed font-light text-neutral-300">
          <p>
            We’re a small group of{" "}
            <span className="underline decoration-teal-400 decoration-solid underline-offset-4">
              builders
            </span>{" "}
            🛠️ who believe{" "}
            <span className="underline decoration-rose-400 decoration-dashed underline-offset-4">
              good design
            </span>{" "}
            shouldn’t start with a template. It should start with your{" "}
            <span className="underline decoration-amber-400 decoration-wavy underline-offset-4">
              taste
            </span>{" "}
            👀, your{" "}
            <span className="underline decoration-sky-400 decoration-dotted underline-offset-4">
              intent
            </span>{" "}
            🎯, your{" "}
            <span className="underline decoration-indigo-400 decoration-solid underline-offset-4">
              story
            </span>{" "}
            📖.
          </p>

          <p>
            Our tool understands what you’re trying to{" "}
            <span className="underline decoration-emerald-300 decoration-dashed underline-offset-4">
              create
            </span>{" "}
            ✍️ and shapes a landing page around it, not the other way around.
          </p>

          <p className="font-normal text-white">
            Just design that feels{" "}
            <span className="underline decoration-fuchsia-300 decoration-dotted underline-offset-4">
              personal
            </span>
            ,{" "}
            <span className="underline decoration-lime-300 decoration-solid underline-offset-4">
              thoughtful
            </span>
            , and{" "}
            <span className="underline decoration-orange-300 decoration-wavy underline-offset-4">
              yours
            </span>{" "}
            ✨.
          </p>
        </div>
      </div>
    </section>
  );
}
