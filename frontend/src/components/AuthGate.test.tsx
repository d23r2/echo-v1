import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getAuthStatus, login, logout } from "../api/client";
import AuthGate from "./AuthGate";

vi.mock("../api/client", () => ({
  getAuthStatus: vi.fn(), login: vi.fn(), logout: vi.fn(), clearSessionToken: vi.fn(),
}));

beforeEach(() => { vi.clearAllMocks(); });

describe("authentication gate", () => {
  it("keeps data-fetching children unmounted until login and signs out", async () => {
    vi.mocked(getAuthStatus).mockResolvedValue({ configured: true, authenticated: false });
    vi.mocked(login).mockResolvedValue();
    vi.mocked(logout).mockResolvedValue();
    render(<AuthGate><p>Private application</p></AuthGate>);
    expect(screen.queryByText("Private application")).not.toBeInTheDocument();
    const input = await screen.findByLabelText("Password");
    const password = crypto.randomUUID();
    fireEvent.change(input, { target: { value: password } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Private application")).toBeInTheDocument();
    expect(login).toHaveBeenCalledWith(password);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByLabelText("Password");
    expect(logout).toHaveBeenCalledOnce();
    expect(screen.queryByText("Private application")).not.toBeInTheDocument();
  });

  it("restores a cookie session and closes the application on expiry", async () => {
    vi.mocked(getAuthStatus).mockResolvedValue({ configured: true, authenticated: true });
    render(<AuthGate><p>Private application</p></AuthGate>);
    await screen.findByText("Private application");
    fireEvent(window, new Event("echo-auth-expired"));
    await screen.findByLabelText("Password");
    expect(screen.queryByText("Private application")).not.toBeInTheDocument();
  });

  it("requires offline setup and never offers web enrollment", async () => {
    vi.mocked(getAuthStatus).mockResolvedValue({ configured: false, authenticated: false });
    render(<AuthGate><p>Private application</p></AuthGate>);
    expect(await screen.findByText(/offline setup command/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });

  it("shows failure and clears password input without mounting private children", async () => {
    vi.mocked(getAuthStatus).mockResolvedValue({ configured: true, authenticated: false });
    vi.mocked(login).mockRejectedValue(new Error("unauthorised"));
    render(<AuthGate><p>Private application</p></AuthGate>);
    const input = await screen.findByLabelText("Password");
    fireEvent.change(input, { target: { value: crypto.randomUUID() } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByRole("alert");
    await waitFor(() => expect(input).toHaveValue(""));
    expect(screen.queryByText("Private application")).not.toBeInTheDocument();
  });
});
