declare type PageProps<
  Param = {
    //
  },
> = {
  params: Promise<{ locale: string } & Param>;
};

// For CSS
declare module '*.module.css' {
  const classes: { [key: string]: string };
  export default classes;
}
