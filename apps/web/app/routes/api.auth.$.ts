import { auth } from "~/utils/auth";

export const loader = ({ request }: { request: Request }) => {
    return auth.handler(request);
};

export const action = ({ request }: { request: Request }) => {
    return auth.handler(request);
};
