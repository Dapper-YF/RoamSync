/** Bind each clicked chip to its own subject, including older saved messages.
 * This guard does not resolve place aliases, verify facts or authorize writes.
 */
type SuggestionFollowup = {title: string; followup_question?: string; suggestion_type?: string};
const subjectKey = (value: string) => value.normalize('NFKC').toLocaleLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

export function suggestionFollowup(suggestion: SuggestionFollowup): string {
  const title = suggestion.title.trim();
  const question = suggestion.followup_question?.trim() || '';
  const kind = suggestion.suggestion_type;
  const subject = kind === 'experience' || kind === 'strategy' ? title.split(/[:：]/, 1)[0].trim() || title : title;
  const key = subjectKey(subject);
  if (question && key && subjectKey(question).includes(key)) return question;
  // Replace the whole mismatched sentence; do not attach a correct title to
  // a question that still discusses a different place, or borrow another chip.
  if (kind === 'strategy') return `关于${title}，请结合刚才的问题说说具体怎么做。`;
  if (kind === 'experience') return `聊聊${title}：有哪些具体内容值得了解？`;
  return `我想进一步了解${title}，有哪些值得比较的体验和需要核实的条件？`;
}
