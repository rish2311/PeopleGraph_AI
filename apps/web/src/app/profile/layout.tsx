import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Your profile | PeopleGraph AI',
  description: 'Manage your PeopleGraph AI profile and professional details.',
};

export default function ProfileLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
