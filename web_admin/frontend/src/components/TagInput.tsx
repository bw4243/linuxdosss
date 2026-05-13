import { useState, useCallback, useRef, type KeyboardEvent } from 'react';

interface TagInputProps {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
  label?: string;
}

/**
 * Tag input component. Supports comma-separated input and backspace to delete.
 */
export function TagInput({ value, onChange, placeholder = '输入后按回车或逗号添加', disabled = false, label }: TagInputProps) {
  const [input, setInput] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const addTags = useCallback((raw: string) => {
    const newTags = raw
      .split(/[,，\n]/)
      .map((t) => t.trim())
      .filter((t) => t.length > 0 && !value.includes(t));
    if (newTags.length > 0) {
      onChange([...value, ...newTags]);
    }
  }, [value, onChange]);

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      if (input.trim()) {
        addTags(input);
        setInput('');
      }
    } else if (e.key === 'Backspace' && input === '' && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  };

  const handleBlur = () => {
    if (input.trim()) {
      addTags(input);
      setInput('');
    }
  };

  const removeTag = (idx: number) => {
    onChange(value.filter((_, i) => i !== idx));
  };

  return (
    <div className="tag-input" onClick={() => inputRef.current?.focus()}>
      {label && <span className="tag-input__label">{label}</span>}
      <div className="tag-input__container">
        {value.map((tag, idx) => (
          <span key={idx} className="tag-input__tag">
            {tag}
            {!disabled && (
              <button
                type="button"
                className="tag-input__remove"
                onClick={(e) => { e.stopPropagation(); removeTag(idx); }}
                aria-label={`删除 ${tag}`}
              >
                ×
              </button>
            )}
          </span>
        ))}
        <input
          ref={inputRef}
          type="text"
          className="tag-input__input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={handleBlur}
          placeholder={value.length === 0 ? placeholder : ''}
          disabled={disabled}
        />
      </div>
    </div>
  );
}
