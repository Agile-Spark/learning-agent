import { Bricolage_Grotesque } from 'next/font/google';

const fontSans = Bricolage_Grotesque({
  subsets: ['latin'],
  display: 'swap',
  weight: ['400', '500', '600', '700', '800'],
  variable: '--font-sans',
});

export const fonts = {
  sans: fontSans,
};
