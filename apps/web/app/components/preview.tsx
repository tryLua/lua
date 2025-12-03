type PreviewProps = {
  content: string;
  filePath: string;
  sandboxUrl?: string | null;
};

export default function Preview({ content, filePath, sandboxUrl }: PreviewProps) {
  // If we have a sandbox URL, show that
  if (sandboxUrl) {
    return (
      <iframe
        title="preview"
        className="h-full w-full bg-white"
        sandbox="allow-scripts allow-same-origin allow-forms"
        src={sandboxUrl}
      />
    );
  }

  // Fallback to static preview logic (existing code)
  const getPreviewHtml = (raw: string, path: string) => {
    if (!raw) raw = "";
    const isHTML = /<html|<!doctype html/i.test(raw) || path.endsWith(".html");
    const isJSON = path.endsWith(".json");
    if (isHTML) return raw;
    if (isJSON) {
      let pretty = raw;
      try {
        pretty = JSON.stringify(JSON.parse(raw || "{}"), null, 2);
      } catch (e) {
        pretty = raw;
      }
      return `<!doctype html><html><head><meta charset="utf-8"><title>${path}</title><style>body{background:#0b0b0b;color:#f8f8f2;font-family:ui-monospace, SFMono-Regular, Menlo, Monaco, monospace;padding:16px;white-space:pre-wrap}</style></head><body><pre>${pretty}</pre></body></html>`;
    }
    return `<!doctype html><html><head><meta charset="utf-8"><title>${path}</title><style>body{background:#0b0b0b;color:#f8f8f2;font-family:ui-monospace, SFMono-Regular, Menlo, Monaco, monospace;padding:16px}</style></head><body><div id="app"></div><script>\n/* Previewed from: ${path} */\ntry{\n${raw}\n}catch(e){console.error(e)}\n</script></body></html>`;
  };

  return (
    <iframe
      title="preview"
      className="h-full w-full bg-white"
      sandbox="allow-scripts allow-same-origin allow-forms"
      srcDoc={getPreviewHtml(content, filePath)}
    />
  );
}
