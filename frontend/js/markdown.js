/**
 * AtelierAI — tiny, dependency-free Markdown renderer for mentor replies.
 *
 * Supports the subset the AI mentor is asked to produce:
 * headings, bold, italics, inline code, fenced code, links, blockquotes,
 * ordered/unordered lists and horizontal rules. Input is HTML-escaped before
 * parsing, so raw HTML in a response is shown as text and cannot inject markup.
 */
(function (global) {
  'use strict';

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function escapeAttr(text) {
    return escapeHtml(text).replace(/"/g, '&quot;');
  }

  function renderInline(text) {
    var codes = [];

    // Protect inline code so its contents are not parsed as emphasis.
    text = text.replace(/`([^`\n]+)`/g, function (_, code) {
      codes.push('<code>' + code + '</code>');
      return '\u0000' + (codes.length - 1) + '\u0000';
    });

    text = text
      .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
      .replace(/__([^_\n]+)__/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
      .replace(/(^|[^_])_([^_\n]+)_/g, '$1<em>$2</em>')
      .replace(/~~([^~\n]+)~~/g, '<del>$1</del>')
      .replace(
        /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
        '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
      );

    text = text.replace(/\u0000(\d+)\u0000/g, function (_, index) {
      return codes[Number(index)];
    });

    return text;
  }

  function render(source) {
    if (source === null || source === undefined) return '';

    var text = String(source).replace(/\r\n?/g, '\n').trim();
    if (!text) return '';

    var lines = text.split('\n');
    var out = [];
    var paragraph = [];
    var i = 0;

    function flushParagraph() {
      if (!paragraph.length) return;
      out.push('<p>' + renderInline(paragraph.join(' ')) + '</p>');
      paragraph = [];
    }

    function isListItem(line) {
      return /^[-*\u2022]\s+/.test(line);
    }

    function isOrderedItem(line) {
      return /^\d+[.)]\s+/.test(line);
    }

    while (i < lines.length) {
      var raw = lines[i];
      var line = raw.trim();

      if (!line) {
        flushParagraph();
        i++;
        continue;
      }

      // Fenced code block
      if (/^```/.test(line)) {
        flushParagraph();
        var language = line.slice(3).trim();
        var codeLines = [];
        i++;
        while (i < lines.length && !/^```/.test(lines[i].trim())) {
          codeLines.push(lines[i]);
          i++;
        }
        i++; // closing fence
        out.push(
          '<pre><code' +
            (language ? ' class="language-' + escapeAttr(language) + '"' : '') +
            '>' + escapeHtml(codeLines.join('\n')) + '</code></pre>'
        );
        continue;
      }

      // Horizontal rule
      if (/^(?:-{3,}|\*{3,}|_{3,})$/.test(line)) {
        flushParagraph();
        out.push('<hr>');
        i++;
        continue;
      }

      // Heading (map #..### to h3, deeper to h4 so chat hierarchy stays sane)
      var heading = /^(#{1,6})\s+(.*)$/.exec(line);
      if (heading) {
        flushParagraph();
        var level = heading[1].length <= 3 ? 3 : 4;
        out.push(
          '<h' + level + '>' + renderInline(heading[2].trim()) + '</h' + level + '>'
        );
        i++;
        continue;
      }

      // Blockquote
      if (/^>\s?/.test(line)) {
        flushParagraph();
        var quote = [];
        while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
          quote.push(lines[i].trim().replace(/^>\s?/, ''));
          i++;
        }
        out.push('<blockquote>' + renderInline(quote.join(' ')) + '</blockquote>');
        continue;
      }

      // Unordered list
      if (isListItem(line)) {
        flushParagraph();
        var bullets = [];
        while (i < lines.length) {
          var current = lines[i];
          var currentText = current.trim();
          if (isListItem(currentText)) {
            bullets.push(currentText.replace(/^[-*\u2022]\s+/, ''));
            i++;
            continue;
          }
          // Indented continuation of the previous item.
          if (bullets.length && /^\s{2,}\S/.test(current) && currentText) {
            bullets[bullets.length - 1] += ' ' + currentText;
            i++;
            continue;
          }
          break;
        }
        out.push(
          '<ul>' +
            bullets.map(function (item) {
              return '<li>' + renderInline(item) + '</li>';
            }).join('') +
            '</ul>'
        );
        continue;
      }

      // Ordered list (preserve a non-1 starting number)
      if (isOrderedItem(line)) {
        flushParagraph();
        var start = parseInt(line, 10) || 1;
        var numbers = [];
        while (i < lines.length) {
          var orderedLine = lines[i];
          var orderedText = orderedLine.trim();
          if (isOrderedItem(orderedText)) {
            numbers.push(orderedText.replace(/^\d+[.)]\s+/, ''));
            i++;
            continue;
          }
          if (numbers.length && /^\s{2,}\S/.test(orderedLine) && orderedText) {
            numbers[numbers.length - 1] += ' ' + orderedText;
            i++;
            continue;
          }
          break;
        }
        out.push(
          '<ol' + (start !== 1 ? ' start="' + start + '"' : '') + '>' +
            numbers.map(function (item) {
              return '<li>' + renderInline(item) + '</li>';
            }).join('') +
            '</ol>'
        );
        continue;
      }

      paragraph.push(line);
      i++;
    }

    flushParagraph();
    return out.join('');
  }

  global.AtelierMarkdown = {
    render: render,
    escapeHtml: escapeHtml
  };
})(window);
