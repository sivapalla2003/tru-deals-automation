import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { formatINR, formatNumber } from "@/lib/format";
import { StatusBadge } from "@/components/common/UI";

describe("format helpers", () => {
  it("formats INR values accurately", () => {
    expect(formatINR("1234.50")).toContain("1,234.50");
    expect(formatINR(null)).toBe("Not available");
    expect(formatINR(null, "No reports imported")).toBe("No reports imported");
  });

  it("formats counts safely", () => {
    expect(formatNumber(10500)).toBe("10,500");
    expect(formatNumber(null)).toBe("Not available");
  });
});

describe("StatusBadge", () => {
  it("renders readable labels", () => {
    render(<StatusBadge status="permission_pending" />);
    expect(screen.getByText("permission pending")).toBeInTheDocument();
  });
});
