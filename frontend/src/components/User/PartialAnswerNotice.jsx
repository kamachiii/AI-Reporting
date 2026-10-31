export default function PartialAnswerNotice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" aria-label="Status hasil" className="rounded-md border border-amber-200 bg-amber-50/80 p-3 text-xs leading-relaxed text-amber-900 space-y-1.5">
      <p>{notice.headline}</p>
      {notice.parts.length > 0 && (
        <ul className="list-disc pl-4 space-y-1">
          {notice.parts.map((part, index) => <li key={`${part.title}-${index}`}><span className="font-medium">{part.title}:</span> {part.reason}</li>)}
        </ul>
      )}
    </div>
  );
}
