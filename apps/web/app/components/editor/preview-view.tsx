import { Loader2, Monitor } from "lucide-react";

interface PreviewViewProps {
  url: string | null;
  isLoading?: boolean;
}

export function PreviewView({ url, isLoading = false }: PreviewViewProps) {
  if (url) {
    return (
      <div className="h-full w-full bg-neutral-950 relative">
        {/* URL bar */}
        <div className="absolute top-0 left-0 right-0 bg-neutral-900 border-b border-neutral-800 px-3 py-1.5 flex items-center gap-2 z-10">
          <div className="h-2 w-2 rounded-full bg-green-500" />
          <span className="text-[10px] text-neutral-400 font-mono truncate flex-1">{url}</span>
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
    <div className="h-full w-full bg-neutral-950 flex flex-col items-center justify-center p-8">
      <div className="w-full h-full max-w-2xl max-h-[400px] rounded-xl border border-dashed border-neutral-800 bg-neutral-900/10 flex flex-col items-center justify-center text-neutral-500 gap-4">
        {isLoading ? (
          <>
            <div className="p-4 rounded-full bg-neutral-900 border border-neutral-800">
              <Loader2 className="h-6 w-6 text-blue-500 animate-spin" />
            </div>
            <div className="text-center space-y-1">
              <p className="text-sm font-medium text-neutral-300">Starting Preview...</p>
              <p className="text-xs text-neutral-600">
                Setting up sandbox environment
              </p>
            </div>
          </>
        ) : (
          <>
            <div className="p-4 rounded-full bg-neutral-900 border border-neutral-800">
              <Monitor className="h-6 w-6 text-neutral-600" />
            </div>
            <div className="text-center space-y-1">
              <p className="text-sm font-medium text-neutral-300">Preview Mode</p>
              <p className="text-xs text-neutral-600">
                Generate code to see the live preview here
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
