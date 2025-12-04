import { useState, useRef, useEffect } from "react";
import { Paperclip, ArrowUp, Mic, Globe } from "lucide-react";
import { useNavigate } from "react-router";

export default function HomeInput() {
  const [prompt, setPrompt] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const navigate = useNavigate();

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [prompt]);

  const handleSend = () => {
    if (prompt.trim()) {
      navigate(`/editor?prompt=${encodeURIComponent(prompt)}`);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <section
      id="create"
      className="flex min-h-[60vh] w-full scroll-mt-20 flex-col items-center justify-center bg-black px-4 pt-28 pb-20"
    >
      <div className="w-full max-w-2xl space-y-8">
        <h1 className="mb-6 text-center font-serif text-5xl font-light text-white">
          Build landing pages that feel <br />{" "}
          <span className="bg-linear-to-tl from-blue-300 to-blue-800 bg-clip-text text-transparent">
            uniquely yours.
          </span>
        </h1>

        <p className="mb-10 text-center font-light text-gray-300">
          Describe your vision. We’ll turn it into design.
        </p>

        {/* Input Container - Sharp corners, industrial look */}
        <div className="group relative flex w-full flex-col gap-2 border border-neutral-800 bg-neutral-900/50 p-3 shadow-2xl transition-all duration-200 focus-within:border-blue-600/50 hover:border-neutral-700">
          {/* Textarea Area */}
          <div className="relative flex flex-1 items-center">
            <textarea
              ref={textareaRef}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask Lua to create a prototype..."
              className="flex max-h-[35vh] min-h-[60px] w-full resize-none border-none bg-transparent px-2 py-2 text-base leading-snug text-white outline-none placeholder:text-neutral-500 focus:ring-0"
              rows={1}
            />
          </div>

          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            {/* Left Actions */}
            <div className="flex items-center gap-2">
              <button
                type="button"
                className="inline-flex h-8 items-center gap-2 border border-neutral-800 bg-neutral-900 px-3 text-sm font-medium text-neutral-400 transition-colors hover:border-neutral-700 hover:bg-neutral-800 hover:text-white"
              >
                <Globe className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Library</span>
              </button>
            </div>

            {/* Right Actions */}
            <div className="flex items-center gap-2">
              <button
                onClick={handleSend}
                disabled={!prompt.trim()}
                className="inline-flex h-8 w-8 items-center justify-center bg-white text-black transition-all hover:bg-neutral-200 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-white"
                title="Send"
              >
                <ArrowUp className="h-5 w-5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
