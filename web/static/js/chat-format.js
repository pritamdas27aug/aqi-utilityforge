// Extracted from app.js during ES module split.
import { escapeHtml } from './formatters.js';

const ASSISTANT_SECTION_LABELS = new Set([
  'summary',
  'assessment',
  'current situation',
  'air quality',
  'air quality context',
  'how to check',
  'what to check',
  'where to check',
  'when to check',
  'practical next steps',
  'recommendations',
  'precautions',
  'why this matters',
  'suggested alternatives',
  'important limitations',
  'conclusion',
  'explanation',
  'source information',
  'data source',
  'health guidance',
  'additional information',
  'short assessment',
  'remember',
  'key takeaways',
]);

function isAssistantTableSeparator(line) {
  const cells = String(line)
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function normalizeAssistantLines(lines) {
  const normalized = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (line.startsWith('|') && index + 1 < lines.length && isAssistantTableSeparator(lines[index + 1])) {
      const cells = (row) =>
        row
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((cell) => cell.trim());
      const headers = cells(line);
      index += 2;
      while (index < lines.length && lines[index].startsWith('|')) {
        const values = cells(lines[index]);
        const pieces = values
          .map((value, position) => {
            if (!value) return '';
            return headers[position] ? `${headers[position]}: ${value}` : value;
          })
          .filter(Boolean);
        if (pieces.length) normalized.push(`• ${pieces.join(' ')}`);
        index += 1;
      }
      continue;
    }
    if (!/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) normalized.push(line);
    index += 1;
  }
  return normalized;
}

function formatAssistantText(text) {
  const rawLines = String(text ?? '')
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map((line) => line.trim());
  const lines = normalizeAssistantLines(rawLines);
  const blocks = [];
  let paragraph = [];
  let bullets = [];
  let steps = [];

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(`<p>${escapeHtml(paragraph.join(' '))}</p>`);
      paragraph = [];
    }
  };
  const flushBullets = () => {
    if (bullets.length) {
      blocks.push(`<ul>${bullets.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`);
      bullets = [];
    }
  };
  const flushSteps = () => {
    if (!steps.length) return;
    blocks.push(
      `<ol class="assistant-steps">${steps
        .map((step) => {
          const nested = step.items.length ? `<ul>${step.items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : '';
          return `<li><strong>${escapeHtml(step.text)}</strong>${nested}</li>`;
        })
        .join('')}</ol>`
    );
    steps = [];
  };

  for (const line of lines) {
    if (!line) {
      flushParagraph();
      flushBullets();
      continue;
    }
    const numbered = line.match(/^\d{1,2}[.)]\s+(.+)$/);
    if (numbered) {
      flushParagraph();
      flushBullets();
      steps.push({ text: numbered[1], items: [] });
      continue;
    }
    const bullet = line.match(/^[•\-*]\s+(.*)$/);
    if (bullet) {
      flushParagraph();
      if (steps.length) steps[steps.length - 1].items.push(bullet[1]);
      else bullets.push(bullet[1]);
      continue;
    }
    flushBullets();
    flushSteps();
    const labelledText = line.match(/^([^.!?]{2,60}:)\s+(.+)$/);
    if (labelledText) {
      flushParagraph();
      const label = labelledText[1].replace(/:$/, '').trim();
      if (ASSISTANT_SECTION_LABELS.has(label.toLowerCase())) {
        blocks.push(`<h4>${escapeHtml(label)}</h4><p>${escapeHtml(labelledText[2])}</p>`);
      } else {
        blocks.push(`<p><strong>${escapeHtml(labelledText[1])}</strong> ${escapeHtml(labelledText[2])}</p>`);
      }
      continue;
    }
    const sectionHeading =
      /^[^.!?]{2,80}:$/.test(line) ||
      (line.length <= 60 && !/[.!?:]$/.test(line) && /^[A-Z]/.test(line) && !/^(No|This|Use|For|The|If|Check|Ask|Review|Based|Always|Never|When|Keep|Do|Your|Our)\b/.test(line));
    if (sectionHeading) {
      flushParagraph();
      blocks.push(`<h4>${escapeHtml(line.replace(/:$/, ''))}</h4>`);
    } else {
      paragraph.push(line);
    }
  }
  flushParagraph();
  flushBullets();
  flushSteps();
  return blocks.join('') || `<p>${escapeHtml(String(text ?? '').trim())}</p>`;
}

function renderChatBubble(message) {
  return `<div class="chat-bubble ${message.role === 'user' ? 'user' : 'assistant'}"><span class="bubble-label">${message.role === 'user' ? 'YOU' : 'UtilityForge AI'}</span>${formatAssistantText(message.text)}</div>`;
}

export { ASSISTANT_SECTION_LABELS, isAssistantTableSeparator, normalizeAssistantLines, formatAssistantText, renderChatBubble };
