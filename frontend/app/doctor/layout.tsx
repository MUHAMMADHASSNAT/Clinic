import { DoctorShell } from "@/components/doctor/shell";

export const metadata = { title: "Doctor dashboard" };

export default function DoctorLayout({ children }: { children: React.ReactNode }) {
  return <DoctorShell>{children}</DoctorShell>;
}
