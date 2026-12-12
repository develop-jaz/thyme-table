import { Leaf } from 'lucide-react';

interface BrandMarkProps {
  compact?: boolean;
}

export function BrandMark({ compact = false }: BrandMarkProps) {
  return (
    <div className={`brand-mark ${compact ? 'brand-mark--compact' : ''}`}>
      <span className="brand-mark__icon" aria-hidden="true"><Leaf size={compact ? 17 : 21} strokeWidth={2.8} /></span>
      <span>
        <span className="brand-mark__name">thyme table</span>
        {!compact && <span className="brand-mark__tagline">Good food. More thyme.</span>}
      </span>
    </div>
  );
}
