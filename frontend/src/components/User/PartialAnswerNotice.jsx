export default function PartialAnswerNotice({ notice, onContinue }) {
  if (!notice) return null;
  return (
    <div role="status" aria-label="Status hasil" className="rounded-md border border-caution-200 bg-caution-50/80 p-3 text-xs leading-relaxed text-caution-900 space-y-1.5">
      <p>{notice.headline}</p>
      {notice.parts.length > 0 && (
        <ul className="list-disc pl-4 space-y-1">
          {notice.parts.map((part, index) => <li key={`${part.title}-${index}`}><span className="font-medium">{part.title}:</span> {part.reason}</li>)}
        </ul>
      )}
      {onContinue && (
        <button type="button" onClick={onContinue}
          className="mt-1 rounded-md border border-caution-300 bg-surface/70 px-2.5 py-1 text-[11px] font-medium text-caution-900 hover:bg-surface">
          Lanjutkan pemeriksaan
        </button>
      )}
    </div>
  );
}
