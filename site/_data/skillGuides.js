"use strict";

const loadSkills = require("./skills");

module.exports = () => loadSkills().flatMap(skill =>
  ["en", "zh"].map(locale => ({ skill, locale, path: skill.paths[locale] })),
);
