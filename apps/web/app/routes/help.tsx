import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "~/lib/utils";
import Footer from "~/components/footer";
import Navbar from "~/components/navbar";

export function meta() {
  return [
    { title: "Help Center - Lua" },
    {
      name: "description",
      content: "Get help and find answers to your questions.",
    },
  ];
}

function AccordionItem({
  question,
  children,
  isLast = false,
}: {
  question: string;
  children: React.ReactNode;
  isLast?: boolean;
}) {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <div className={cn("py-4", !isLast && "border-b border-neutral-800")}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex w-full cursor-pointer items-center justify-between text-left"
      >
        <span className="text-white">{question}</span>
        <ChevronDown
          className={cn(
            "h-5 w-5 text-neutral-400 transition-transform",
            isOpen && "rotate-180",
          )}
        />
      </button>
      {isOpen && (
        <div className="pt-3 text-sm text-neutral-400">{children}</div>
      )}
    </div>
  );
}

export default function HelpPage() {
  return (
    <div className="flex min-h-screen flex-col bg-black text-white">
      <Navbar />
      <main className="flex-1 px-6 py-20">
        <div className="mx-auto max-w-xl">
          <header className="mb-12">
            <h1 className="font-serif text-4xl font-normal text-white">
              Help Center
            </h1>
            <p className="mt-3 text-base font-normal text-neutral-400">
              Welcome to Lua! Here’s a quick guide to get you started.
            </p>
          </header>

          <section className="space-y-16">
            <div className="space-y-2">
              <h2 className="text-2xl font-normal text-white">
                Getting Started
              </h2>
              <ol className="mt-6 list-decimal space-y-2.5 pl-5 font-normal">
                <li className="text-neutral-400">
                  <span className="font-medium text-white">
                    Describe Your Vision:
                  </span>{" "}
                  On the home page, use the main input field to describe the
                  website or component you want to create.
                </li>
                <li className="text-neutral-400">
                  <span className="font-medium text-white">
                    Start Generating:
                  </span>{" "}
                  Click the "Create" button to go to the editor, where Lua will
                  generate code based on your prompt.
                </li>
                <li className="text-neutral-400">
                  <span className="font-medium text-white">
                    Review and Iterate:
                  </span>{" "}
                  Once generated, review the code and live preview. Use the chat
                  to ask for changes or new features.
                </li>
              </ol>
            </div>

            <div className="space-y-2">
              <h2 className="text-2xl font-normal text-white">
                Frequently Asked Questions
              </h2>
              <div className="mt-6">
                <AccordionItem question="How does the credit system work?">
                  <p>
                    Every generation task consumes credits. Free users receive a
                    weekly allowance of credits. Pro users get a larger monthly
                    allowance and have the ability to purchase additional
                    credits as needed.
                  </p>
                </AccordionItem>
                <AccordionItem question="Can I export my code?">
                  <p>
                    Yes! Code export is available for Pro users. In the editor,
                    you can use the "Download" button in the header to get a ZIP
                    file of your entire project.
                  </p>
                </AccordionItem>
                <AccordionItem
                  question="How do I see a live preview?"
                  isLast={true}
                >
                  <p>
                    The editor has a "Preview" mode. Click the "Preview" button
                    in the workspace header to switch from the code view to a
                    live, interactive preview of your application.
                  </p>
                </AccordionItem>
              </div>
            </div>
          </section>
        </div>
      </main>
      <Footer />
    </div>
  );
}
