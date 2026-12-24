"use strict";
const { JSDOM } = require("jsdom");

exports.parseHTML = html => {
  const dom = new JSDOM(html);
  return { document: dom.window.document, window: dom.window, serialize: () => dom.serialize() };
};
exports.DOMParser = new JSDOM("").window.DOMParser;
