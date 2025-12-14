import { Loader2, Monitor } from "lucide-react";

interface PreviewViewProps {
  url: string | null;
  isLoading?: boolean;
}

export function PreviewView({ url, isLoading = false }: PreviewViewProps) {
  if (url) {
    return (
      <div className="relative h-full w-full bg-black">
        {/* URL bar */}
        <div className="absolute top-0 right-0 left-0 z-10 flex items-center gap-2 border-b border-neutral-800 bg-neutral-900 px-3 py-1.5">
          <div className="h-2 w-2 bg-green-500" />
          <span className="flex-1 truncate font-mono text-[10px] text-neutral-400">
            {url}
          </span>
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[10px] text-blue-400 hover:text-blue-300"
          >
            Open ↗
          </a>
        </div>
        <iframe
          src={url}
          className="h-full w-full border-0 pt-8"
          title="Preview"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
        />
      </div>
    );
  }

  return (
    <div className="flex h-full w-full flex-col items-center justify-center bg-black p-8">
      <div className="flex h-full max-h-[400px] w-full max-w-2xl flex-col items-center justify-center gap-4 border border-dashed border-neutral-800 bg-neutral-900/10 text-neutral-500">
        {isLoading ? (
          <>
            <div className="border border-neutral-800 bg-neutral-900 p-4">
              <Loader2 className="h-6 w-6 animate-spin text-blue-500" />
            </div>
            <div className="space-y-1 text-center">
              <p className="text-sm font-medium text-neutral-300">
                Starting Preview...
              </p>
              <p className="text-xs font-light text-neutral-600">
                Setting up sandbox environment
              </p>
            </div>
          </>
        ) : (
          <>
            <div className="border border-neutral-800 bg-neutral-900 p-4">
              <Monitor className="h-6 w-6 text-neutral-600" />
            </div>
            <div className="space-y-1 text-center">
              <p className="text-sm font-medium text-neutral-300">
                Preview Mode
              </p>
              <p className="text-xs font-light text-neutral-600">
                Generate code to see the live preview here
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
