%% SPDX-License-Identifier: Apache-2.0
-module(knytos_application_demo).
-behaviour(application).
-behaviour(supervisor).
-export([start/2, prep_stop/1, stop/1, init/1]).

start(normal, []) ->
    {ok, knytos_application_demo} = application:get_application(),
    {ok, Initial} = application:get_env(initial),
    {ok, Observer} = application:get_env(observer),
    {ok, Sup} = supervisor:start_link({local, knytos_application_sup}, ?MODULE,
                                    {Initial, Observer}),
    Observer ! {application_callback, start, Initial, Sup},
    {ok, Sup, {Observer, Initial}}.

prep_stop({Observer, Initial} = State) ->
    true = is_pid(whereis(knytos_application_counter)),
    Observer ! {application_callback, prep_stop, Initial},
    State.

stop({Observer, Initial}) ->
    undefined = whereis(knytos_application_counter),
    undefined = whereis(knytos_application_sup),
    Observer ! {application_callback, stop, Initial},
    ok.

init({Initial, Observer}) ->
    Child = #{id => counter, start => {knytos_application_counter, start_link, [Initial, Observer]},
              restart => permanent, shutdown => 2000,
              type => worker, modules => [knytos_application_counter]},
    {ok, {#{strategy => one_for_one, intensity => 1, period => 5}, [Child]}}.
