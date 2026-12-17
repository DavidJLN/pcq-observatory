import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { LANGUAGE_STORAGE_KEY, LanguageProvider, useLanguage } from "../i18n/LanguageContext";
import { LanguageSwitcher } from "./LanguageSwitcher";

// Un texte traduit quelconque, pour voir la langue changer à l'écran.
function Title() {
  const { t } = useLanguage();
  return <h1>{t.title}</h1>;
}

function renderPage() {
  return render(
    <LanguageProvider>
      <LanguageSwitcher />
      <Title />
    </LanguageProvider>,
  );
}

describe("LanguageSwitcher", () => {
  beforeEach(() => localStorage.clear());
  afterEach(cleanup);

  it("propose les trois langues, chacune avec son drapeau", () => {
    renderPage();
    for (const name of ["Français", "English", "Deutsch"]) {
      const button = screen.getByRole("button", { name });
      // Le drapeau est décoratif (le nom de la langue suffit aux lecteurs d'écran), mais
      // il doit être là.
      expect(button.querySelector("svg")).not.toBeNull();
    }
  });

  it("part de la langue mémorisée", () => {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, "de");
    renderPage();
    expect(screen.getByRole("button", { name: "Deutsch" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
    expect(document.documentElement.lang).toBe("de");
  });

  it("change la langue de la page, et la mémorise", () => {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, "en");
    renderPage();
    const before = screen.getByRole("heading").textContent;

    fireEvent.click(screen.getByRole("button", { name: "Français" }));

    expect(screen.getByRole("heading").textContent).not.toBe(before);
    expect(screen.getByRole("button", { name: "Français" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
    expect(document.documentElement.lang).toBe("fr");
    expect(localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("fr");
  });
});
