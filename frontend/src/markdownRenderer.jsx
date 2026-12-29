function renderInlineMarkdown(text, keyPrefix) {
  return text
    .split(/(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g)
    .map((part, index) => {
      const key = `${keyPrefix}-${index}`;
      if (part.startsWith("`") && part.endsWith("`")) {
        return <code className="answer-inline-code" key={key}>{part.slice(1, -1)}</code>;
      }
      if (
        (part.startsWith("**") && part.endsWith("**")) ||
        (part.startsWith("__") && part.endsWith("__"))
      ) {
        return <strong key={key}>{part.slice(2, -2)}</strong>;
      }
      if (
        (part.startsWith("*") && part.endsWith("*")) ||
        (part.startsWith("_") && part.endsWith("_"))
      ) {
        return <em key={key}>{part.slice(1, -1)}</em>;
      }
      return part;
    });
}

function parseTableRow(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return [];
  return trimmed
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function renderMarkdownTable(header, separator, rows, key) {
  const alignments = separator.map((cell) =>
    cell.startsWith(":") && cell.endsWith(":")
      ? "center"
      : cell.endsWith(":")
        ? "right"
        : "left",
  );
  return (
    <div className="answer-table-wrap" key={key}>
      <table className="answer-table">
        <thead>
          <tr>
            {header.map((cell, cellIndex) => (
              <th
                key={`${key}-heading-${cellIndex}`}
                style={{ textAlign: alignments[cellIndex] }}
              >
                {renderInlineMarkdown(cell, `${key}-heading-${cellIndex}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={`${key}-row-${rowIndex}`}>
              {header.map((_, cellIndex) => (
                <td
                  key={`${key}-row-${rowIndex}-cell-${cellIndex}`}
                  style={{ textAlign: alignments[cellIndex] }}
                >
                  {renderInlineMarkdown(
                    row[cellIndex] ?? "",
                    `${key}-row-${rowIndex}-cell-${cellIndex}`,
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderMarkdownText(text, partIndex, headingOffset) {
  const lines = text.split(/\r?\n/);
  const elements = [];
  let paragraph = [];
  let lineIndex = 0;

  function flushParagraph() {
    if (!paragraph.length) return;
    const key = `text-${partIndex}-${elements.length}`;
    elements.push(
      <p className="answer-paragraph" key={key}>
        {renderInlineMarkdown(paragraph.join(" "), key)}
      </p>,
    );
    paragraph = [];
  }

  while (lineIndex < lines.length) {
    const line = lines[lineIndex].trim();
    if (!line) {
      flushParagraph();
      lineIndex += 1;
      continue;
    }

    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      const key = `text-${partIndex}-${elements.length}`;
      const Heading = `h${Math.min(6, heading[1].length + headingOffset)}`;
      elements.push(
        <Heading className="answer-heading" key={key}>
          {renderInlineMarkdown(heading[2], key)}
        </Heading>,
      );
      lineIndex += 1;
      continue;
    }

    if (/^(---|\*\*\*|___)\s*$/.test(line)) {
      flushParagraph();
      elements.push(
        <hr className="answer-rule" key={`text-${partIndex}-${elements.length}`} />,
      );
      lineIndex += 1;
      continue;
    }

    const header = parseTableRow(line);
    const separator =
      lineIndex + 1 < lines.length ? parseTableRow(lines[lineIndex + 1]) : [];
    if (
      header.length > 0 &&
      header.length === separator.length &&
      separator.every((cell) => /^:?-{3,}:?$/.test(cell))
    ) {
      flushParagraph();
      const rows = [];
      lineIndex += 2;
      while (
        lineIndex < lines.length &&
        lines[lineIndex].trim() &&
        lines[lineIndex].includes("|")
      ) {
        rows.push(parseTableRow(lines[lineIndex]));
        lineIndex += 1;
      }
      elements.push(
        renderMarkdownTable(
          header,
          separator,
          rows,
          `text-${partIndex}-${elements.length}`,
        ),
      );
      continue;
    }

    const unorderedItem = /^[-*]\s+(.+)$/.exec(line);
    const orderedItem = /^\d+\.\s+(.+)$/.exec(line);
    if (unorderedItem || orderedItem) {
      flushParagraph();
      const isOrdered = Boolean(orderedItem);
      const items = [];
      while (lineIndex < lines.length) {
        const itemLine = lines[lineIndex].trim();
        const match = isOrdered
          ? /^\d+\.\s+(.+)$/.exec(itemLine)
          : /^[-*]\s+(.+)$/.exec(itemLine);
        if (!match) break;
        items.push(match[1]);
        lineIndex += 1;
      }
      const key = `text-${partIndex}-${elements.length}`;
      const List = isOrdered ? "ol" : "ul";
      elements.push(
        <List className="answer-list" key={key}>
          {items.map((item, itemIndex) => (
            <li key={`${key}-${itemIndex}`}>
              {renderInlineMarkdown(item, `${key}-${itemIndex}`)}
            </li>
          ))}
        </List>,
      );
      continue;
    }

    paragraph.push(line);
    lineIndex += 1;
  }

  flushParagraph();
  return elements;
}

export function renderMarkdownContent(text, headingOffset = 2) {
  return text.split(/(```[\s\S]*?```)/g).flatMap((part, partIndex) => {
    const codeBlock = part.match(/^```[^\r\n]*\r?\n([\s\S]*?)\r?\n?```$/);
    if (codeBlock) {
      return [
        <pre className="answer-code" key={`code-${partIndex}`}>
          <code>{codeBlock[1]}</code>
        </pre>,
      ];
    }

    return renderMarkdownText(part, partIndex, headingOffset);
  });
}
